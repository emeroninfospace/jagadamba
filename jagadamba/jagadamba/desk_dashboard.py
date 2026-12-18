"""The animated dashboard at the top of each role desk (Sales Desk, Stores, ...).

One Custom HTML Block ("Desk Dashboard") serves every desk. It shows the desk's own Number
Cards and its Count / Sum / Group By Dashboard Charts, worked out here for the company picked in
the dashboard header. Report and Custom charts are drawn by Frappe in the browser, so they stay
on the desk as ordinary chart widgets under the dashboard.
"""
import frappe
from frappe.utils import getdate, nowdate

from jagadamba.jagadamba.sales_dashboard import _default_company

BLOCK = "Desk Dashboard"
# Desks that open with this dashboard, in the order of the sidebar.
DESKS = ("Jagadamba", "Design", "Project Desk", "Sales Desk", "Procurement Desk", "Production",
	"Quality Desk", "Logistics Desk", "Maintenance Desk", "Stores")
# Chart types worked out on the server; the rest stay as Frappe chart widgets.
SERVER_CHARTS = ("Count", "Sum", "Average", "Group By")


@frappe.whitelist()
def get_desk_dashboard(workspace, company=None):
	desk = frappe.get_cached_doc("Workspace", workspace)
	roles = {row.role for row in desk.get("roles") or []}
	if roles and not roles & set(frappe.get_roles()):
		frappe.throw(frappe._("Not permitted"), frappe.PermissionError)
	company = company or _default_company()
	currency = frappe.get_cached_value("Company", company, "default_currency") if company else None

	# The desk's Number Cards and Charts tables, not its layout: the layout shows this dashboard
	# in place of the cards, and keeps only the report charts Frappe draws itself.
	cards, charts = [], []
	for row in desk.get("number_cards") or []:
		card = number_card(row.number_card_name, company, currency) if row.number_card_name else None
		if card:
			cards.append(card)
	for row in desk.get("charts") or []:
		chart = dashboard_chart(row.chart_name, company, currency) if row.chart_name else None
		if chart:
			charts.append(chart)
	return {"company": company, "currency": currency, "cards": cards, "charts": charts}


def number_card(name, company, currency):
	from frappe.desk.doctype.number_card.number_card import get_result

	card = frappe.get_cached_doc("Number Card", name)
	# Older ERPNext cards leave the type empty; Frappe treats those as Document Type cards too.
	if (card.type or "Document Type") != "Document Type" or not frappe.has_permission(card.document_type, "read"):
		return None
	filters = card_filters(card, company)
	try:
		value = get_result(card.as_dict(), [list(f) for f in filters])
	except Exception:
		frappe.log_error(title=f"Desk Dashboard: number card {name}")
		return None
	return {
		"name": name,
		"label": card.label or name,
		"doctype": card.document_type,
		"value": value,
		"currency": currency if card.function == "Sum" else None,
		"route_options": route_options(filters),
	}


def card_filters(card, company):
	doctype = card.document_type
	filters = [list(f) for f in frappe.parse_json(card.filters_json or "[]") or []]
	if card.name.lower().startswith("monthly"):
		# ERPNext's "Monthly ..." cards ship with a fixed 2020 creation range; show this month.
		filters = [f for f in filters if not (len(f) > 2 and f[1] == "creation" and str(f[2]).lower() == "between")]
		filters.append([doctype, "creation", "Timespan", "this month", False])
	for f in frappe.parse_json(card.dynamic_filters_json or "[]") or []:
		# Browser-side expressions: the company comes from the header; a Between on a date is
		# the current fiscal year.
		if len(f) > 3 and str(f[2]).lower() == "between":
			filters.append([f[0], f[1], "between", fiscal_year(company), False])
	filters.extend(company_filter(doctype, company))
	return filters


def company_filter(doctype, company):
	if not company:
		return []
	if frappe.get_meta(doctype).has_field("company"):
		return [[doctype, "company", "=", company, False]]
	if doctype == "Bin":
		warehouses = frappe.get_all("Warehouse", filters={"company": company}, pluck="name")
		return [[doctype, "warehouse", "in", warehouses or [""], False]]
	return []


def fiscal_year(company):
	try:
		from erpnext.accounts.utils import get_fiscal_year

		_, start, end = get_fiscal_year(nowdate(), company=company)[:3]
	except Exception:
		today = getdate(nowdate())
		start, end = today.replace(month=1, day=1), today.replace(month=12, day=31)
	return [str(start), str(end)]


def route_options(filters):
	"""Plain "=" filters, so a tile opens its list already filtered."""
	options = {}
	for f in filters:
		if len(f) > 3 and f[2] == "=" and isinstance(f[3], (str, int, float)):
			options[f[1]] = f[3]
	return options


def dashboard_chart(name, company, currency):
	# Not dashboard_chart.get(): it caches by chart name, which would mix companies and overwrite
	# what Frappe's own chart widgets show.
	from frappe.desk.doctype.dashboard_chart.dashboard_chart import (
		get_chart_config,
		get_group_by_chart_config,
	)

	chart = frappe.get_cached_doc("Dashboard Chart", name)
	if chart.chart_type not in SERVER_CHARTS or chart.type == "Heatmap" \
			or not frappe.has_permission(chart.document_type, "read"):
		return None
	filters = frappe.parse_json(chart.filters_json or "[]") or []
	if isinstance(filters, dict):
		filters = [[chart.document_type, key, "=", value, False] for key, value in filters.items()]
	filters = [list(f) for f in filters] + company_filter(chart.document_type, company)
	filters.append([chart.document_type, "docstatus", "<", 2, False])
	try:
		if chart.chart_type == "Group By":
			result = get_group_by_chart_config(chart, filters)
		else:
			dated = chart.timespan == "Select Date Range"
			result = get_chart_config(chart, filters, chart.timespan, chart.time_interval,
				chart.from_date if dated else None, chart.to_date if dated else None)
	except Exception:
		frappe.log_error(title=f"Desk Dashboard: chart {name}")
		return None
	datasets = (result or {}).get("datasets") or [{}]
	return {
		"name": name,
		"label": chart.chart_name,
		"doctype": chart.document_type,
		"kind": "group" if chart.chart_type == "Group By" else "time",
		"labels": [str(label) for label in (result or {}).get("labels") or []],
		"values": [float(v or 0) for v in datasets[0].get("values") or []],
		"currency": currency if chart.chart_type == "Sum" else None,
		"group_by": chart.group_by_based_on if chart.chart_type == "Group By" else None,
	}

