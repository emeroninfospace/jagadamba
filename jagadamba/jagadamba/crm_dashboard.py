"""Data for the CRM Dashboard block on the CRM workspace: where leads come from, how far they get
(quoted, ordered) and who is working them."""
import json

import frappe
from frappe.utils import add_months, getdate, nowdate

from jagadamba.jagadamba.sales_dashboard import _default_company, _resolve_period

BLOCK = "CRM Dashboard"
WORKSPACE = "CRM"
# Lead statuses that still need work; the rest are won, lost or parked.
OPEN_STATUSES = ("Lead", "Open", "Replied", "Interested", "Opportunity", "Quotation")
LOST_STATUSES = ("Lost Quotation", "Do Not Contact")
# A lead counts as quoted when a live quotation is made out to it, or to its existing customer with
# the lead as Enquiry Reference (see quotation_overrides).
_QUOTED = """EXISTS (SELECT 1 FROM `tabQuotation` q WHERE q.docstatus < 2 AND q.company = %(company)s
	AND ((q.quotation_to = 'Lead' AND q.party_name = l.name) OR q.enquiry_reference = l.name){extra})"""
QUOTED = _QUOTED.format(extra="")
ORDERED = _QUOTED.format(extra=" AND q.status IN ('Ordered', 'Partially Ordered')")


@frappe.whitelist()
def get_crm_dashboard_data(period="this_month", date_from=None, date_to=None, company=None):
	company = company or _default_company()
	span = _resolve_period(period, date_from, date_to)
	args = {"company": company, "start": span["start"], "end": span["end"]}
	in_period = "l.company = %(company)s AND DATE(l.creation) BETWEEN %(start)s AND %(end)s"

	return {
		"period_label": span["label"],
		"company": company,
		"kpis": get_kpis(in_period, args),
		"status_split": _split("l.status", in_period, args),
		"source_split": _split("l.source", in_period, args),
		"type_split": _split("l.custom_types", in_period, args),
		"team": get_team(in_period, args),
		"enquiry_status": get_enquiry_status(company),
		"monthly_trend": get_monthly_trend(company),
		"recent_leads": get_recent_leads(company),
	}


def get_kpis(in_period, args):
	row = frappe.db.sql(
		f"""SELECT COUNT(*) AS new_leads,
			IFNULL(SUM({QUOTED}), 0) AS quoted,
			IFNULL(SUM({ORDERED}), 0) AS ordered,
			IFNULL(SUM(l.status IN %(lost)s), 0) AS lost,
			IFNULL(SUM(IFNULL(l.custom_customers, '') != ''), 0) AS existing_customer
		FROM `tabLead` l WHERE {in_period}""",
		dict(args, lost=LOST_STATUSES), as_dict=True,
	)[0]
	open_leads = frappe.db.count("Lead", {"company": args["company"], "status": ["in", OPEN_STATUSES]})
	opportunities = frappe.db.sql(
		"""SELECT COUNT(*) AS cnt, IFNULL(SUM(opportunity_amount), 0) AS total FROM `tabOpportunity`
		WHERE company = %(company)s AND status IN ('Open', 'Replied', 'Quotation')""",
		args, as_dict=True,
	)[0]
	new_leads = int(row.new_leads or 0)
	return {
		"new_leads": new_leads,
		"open_leads": open_leads,
		"quoted": int(row.quoted or 0),
		"ordered": int(row.ordered or 0),
		"lost": int(row.lost or 0),
		"existing_customer": int(row.existing_customer or 0),
		"quote_rate": rate(row.quoted, new_leads),
		"win_rate": rate(row.ordered, new_leads),
		"open_opportunities": int(opportunities.cnt or 0),
		"opportunity_value": opportunities.total or 0,
	}


def rate(part, whole):
	"""Percentage of whole, one decimal; 0 when there is nothing to divide by."""
	return round(float(part or 0) / whole * 100, 1) if whole else 0


def _split(column, in_period, args):
	return frappe.db.sql(
		f"""SELECT IFNULL(NULLIF({column}, ''), 'Not Set') AS label, COUNT(*) AS count
		FROM `tabLead` l WHERE {in_period} GROUP BY IFNULL(NULLIF({column}, ''), 'Not Set')
		ORDER BY count DESC, label""",
		args, as_dict=True,
	)


def get_team(in_period, args):
	"""Leads per owner in the period, with how many of them were quoted."""
	return frappe.db.sql(
		f"""SELECT IFNULL(NULLIF(l.lead_owner, ''), 'Unassigned') AS lead_owner,
			IFNULL(MAX(u.full_name), IFNULL(NULLIF(l.lead_owner, ''), 'Unassigned')) AS full_name,
			COUNT(*) AS count, IFNULL(SUM({QUOTED}), 0) AS quoted
		FROM `tabLead` l LEFT JOIN `tabUser` u ON u.name = l.lead_owner
		WHERE {in_period} GROUP BY IFNULL(NULLIF(l.lead_owner, ''), 'Unassigned')
		ORDER BY count DESC LIMIT 8""",
		args, as_dict=True,
	)


def get_enquiry_status(company):
	"""Where the open Oil & Gas enquiries stand (Enquiry Status on the Lead)."""
	return frappe.db.sql(
		"""SELECT enquiry_status AS label, COUNT(*) AS count FROM `tabLead`
		WHERE company = %(company)s AND IFNULL(enquiry_status, '') != '' AND status IN %(open)s
		GROUP BY enquiry_status ORDER BY count DESC""",
		{"company": company, "open": OPEN_STATUSES}, as_dict=True,
	)


def month_starts(today, months=6):
	"""First day of each of the last `months` months, oldest first, ending with today's month."""
	first = getdate(today).replace(day=1)
	return [getdate(add_months(first, -n)) for n in range(months - 1, -1, -1)]


def get_monthly_trend(company):
	"""New and quoted leads per month of lead creation, for the last six months."""
	starts = month_starts(nowdate())
	rows = frappe.db.sql(
		f"""SELECT DATE_FORMAT(l.creation, '%%Y-%%m') AS ym, COUNT(*) AS leads,
			IFNULL(SUM({QUOTED}), 0) AS quoted
		FROM `tabLead` l WHERE l.company = %(company)s AND DATE(l.creation) >= %(start)s GROUP BY ym""",
		{"company": company, "start": starts[0]}, as_dict=True,
	)
	by_month = {r.ym: r for r in rows}
	trend = []
	for start in starts:
		row = by_month.get(start.strftime("%Y-%m")) or {}
		trend.append({"month": start.strftime("%b"), "leads": int(row.get("leads") or 0),
			"quoted": int(row.get("quoted") or 0)})
	return trend


def get_recent_leads(company, limit=8):
	return frappe.get_all(
		"Lead",
		fields=["name", "lead_name", "company_name", "status", "custom_types", "custom_customers",
			"source", "creation"],
		filters={"company": company},
		order_by="creation desc",
		limit=limit,
	)


def with_dashboard(content, block=BLOCK):
	"""The workspace content (list of blocks) with the dashboard first, or None when it is there."""
	if any(b.get("type") == "custom_block" and (b.get("data") or {}).get("custom_block_name") == block
			for b in content):
		return None
	return [
		{"id": "jgdCrmDash", "type": "custom_block", "data": {"custom_block_name": block, "col": 12}},
		{"id": "jgdCrmGap", "type": "spacer", "data": {"col": 12}},
		*content,
	]


def add_to_workspace():
	"""Puts the CRM Dashboard at the top of the standard CRM workspace. Runs on every migrate,
	because an ERPNext update can re-import that workspace and drop the block."""
	if not (frappe.db.exists("Workspace", WORKSPACE) and frappe.db.exists("Custom HTML Block", BLOCK)):
		return
	content = frappe.db.get_value("Workspace", WORKSPACE, "content")
	if not isinstance(content, str):
		return
	updated = with_dashboard(json.loads(content or "[]"))
	if updated is not None:
		# Direct writes: saving the doc would export ERPNext's workspace file on a developer site.
		frappe.db.set_value("Workspace", WORKSPACE, "content", json.dumps(updated), update_modified=False)
	if not frappe.db.exists("Workspace Custom Block", {"parent": WORKSPACE, "custom_block_name": BLOCK}):
		idx = frappe.db.count("Workspace Custom Block", {"parent": WORKSPACE, "parenttype": "Workspace"})
		frappe.get_doc({
			"doctype": "Workspace Custom Block", "parent": WORKSPACE, "parenttype": "Workspace",
			"parentfield": "custom_blocks", "idx": idx + 1, "custom_block_name": BLOCK, "label": BLOCK,
		}).db_insert()
	frappe.clear_cache()
