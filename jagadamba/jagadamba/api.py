import json

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate, today


@frappe.whitelist()
def create_drawing(project):
	existing = frappe.db.get_value(
		"Documents",
		{"project": project, "docstatus": ["!=", 2]},
		"name",
	)
	if existing:
		return {"existing": existing}

	proj = frappe.db.get_value(
		"Project", project,
		["sales_order", "customer", "custom_types", "custom_vehicle_type", "oil_gas_item"],
		as_dict=True,
	)

	drawing = frappe.new_doc("Documents")
	drawing.project = project

	if proj:
		drawing.sales_order = proj.sales_order
		drawing.customer = proj.customer
		if proj.custom_types:
			drawing.type = proj.custom_types
		if proj.custom_vehicle_type:
			drawing.vehicle_type = proj.custom_vehicle_type
		if proj.oil_gas_item:
			drawing.oil_gas_item = proj.oil_gas_item
		finished_item = proj.oil_gas_item or proj.custom_vehicle_type or ""
		if finished_item:
			drawing.item = finished_item

	if drawing.customer:
		drawing.customer_name = frappe.db.get_value("Customer", drawing.customer, "customer_name") or ""

	drawing.project_budget = frappe.db.get_value(
		"Project Budget",
		{"project": project, "docstatus": 1},
		"name",
	)

	return drawing


@frappe.whitelist()
def create_bom_from_drawing(drawing):
	doc = frappe.get_doc("Documents", drawing)
	if not doc.item:
		frappe.throw("Please set the Item field on the Documents record before creating a BOM.")

	bom = frappe.new_doc("BOM")
	bom.item = doc.item
	bom.project = doc.project
	bom.quantity = 1
	if doc.type:
		bom.custom_types = doc.type
	if doc.oil_gas_item:
		bom.oil_gas_item = doc.oil_gas_item

	return bom


def sales_order_finished_items(sales_order, type_name=None):
	"""Item codes on a Sales Order that are finished goods of its Type (Finished Item Group and its
	sub-groups), in line order. Without a configured group every line counts."""
	if not sales_order:
		return []
	from jagadamba.jagadamba.type_settings import get_configuration

	lines = frappe.get_all("Sales Order Item", filters={"parent": sales_order, "parenttype": "Sales Order"},
		fields=["item_code", "item_group"], order_by="idx")
	group = get_configuration(type_name if type_name and frappe.db.exists("Type", type_name) else None)[
		"finished_item_group"]
	if group and frappe.db.exists("Item Group", group):
		lft, rgt = frappe.db.get_value("Item Group", group, ["lft", "rgt"])
		groups = set(frappe.get_all("Item Group", filters={"lft": [">=", lft], "rgt": ["<=", rgt]}, pluck="name"))
		lines = [line for line in lines if line.item_group in groups]
	return list(dict.fromkeys(line.item_code for line in lines if line.item_code))


@frappe.whitelist()
def create_bom_from_project(project, item=None):
	"""A new BOM for the Project's finished item: its Job Item or Vehicle Type, else the finished
	good on its Sales Order. With several finished goods on the order, returns {"choose": [...]}
	and the form asks which one (then calls again with item)."""
	frappe.has_permission("BOM", "create", throw=True)
	proj = frappe.db.get_value(
		"Project", project,
		["custom_types", "custom_vehicle_type", "oil_gas_item", "sales_order"],
		as_dict=True,
	)
	if not proj:
		frappe.throw(frappe._("Project not found."))

	finished_item = proj.oil_gas_item or proj.custom_vehicle_type or None
	if not finished_item:
		choices = sales_order_finished_items(proj.sales_order, proj.custom_types)
		if item and item in choices:
			finished_item = item
		elif len(choices) == 1:
			finished_item = choices[0]
		elif choices:
			return {"choose": choices}
	if not finished_item:
		frappe.throw(frappe._("Set the Vehicle Type or Job Item on the Project, or add the finished good "
			"item to its Sales Order, before creating a BOM."))

	bom = frappe.new_doc("BOM")
	bom.item = finished_item
	bom.project = project
	bom.quantity = 1
	if proj.custom_types:
		bom.custom_types = proj.custom_types
	if proj.oil_gas_item:
		bom.oil_gas_item = proj.oil_gas_item

	return bom


@frappe.whitelist()
def create_project_budget(project):
	existing = frappe.db.get_value(
		"Project Budget",
		{"project": project, "docstatus": ["!=", 2]},
		"name",
	)
	if existing:
		return {"existing": existing}

	proj = frappe.db.get_value(
		"Project", project,
		["sales_order", "customer", "custom_types", "custom_vehicle_type", "oil_gas_item"],
		as_dict=True,
	)

	try:
		from frappe.utils.data import get_fiscal_year
		fiscal_year = get_fiscal_year(today())[0]
	except Exception:
		fiscal_year = None

	pb = frappe.new_doc("Project Budget")
	pb.project = project
	pb.fiscal_year = fiscal_year

	if proj:
		pb.sales_order = proj.sales_order
		pb.customer = proj.customer
		if proj.custom_types:
			pb.custom_types = proj.custom_types
		if proj.custom_vehicle_type:
			pb.custom_vehicle_type = proj.custom_vehicle_type
		if proj.oil_gas_item:
			pb.oil_gas_item = proj.oil_gas_item

	if pb.customer:
		pb.customer_name = frappe.db.get_value("Customer", pb.customer, "customer_name") or ""

	return pb


@frappe.whitelist()
def create_material_request_from_bom(bom):
	frappe.has_permission("Material Request", "create", throw=True)
	bom_doc = frappe.get_doc("BOM", bom)
	bom_doc.check_permission("read")

	if not bom_doc.items:
		frappe.throw(_("BOM {0} has no items to request.").format(bom))

	mr = frappe.new_doc("Material Request")
	mr.material_request_type = "Purchase"
	mr.transaction_date = today()
	mr.schedule_date = today()
	mr.company = bom_doc.company

	if bom_doc.project:
		mr.project = bom_doc.project
		proj = frappe.db.get_value("Project", bom_doc.project,
			["custom_types", "custom_vehicle_type", "oil_gas_item"], as_dict=True) or {}
		mr.custom_types = proj.get("custom_types") or ""
		mr.custom_vehicle_type = proj.get("custom_vehicle_type") or ""
		mr.oil_gas_item = proj.get("oil_gas_item") or ""

	# Exploded items are the raw materials of every sub-assembly level, in stock UOM; a cutting
	# list repeats an item on many lines, so request each item once with its total.
	totals = {}
	for item in bom_doc.get("exploded_items") or []:
		line = totals.setdefault(item.item_code, {"item": item, "qty": 0})
		line["qty"] += flt(item.stock_qty)
	if not totals:
		for item in bom_doc.items:
			line = totals.setdefault((item.item_code, item.uom or item.stock_uom), {"item": item, "qty": 0})
			line["qty"] += flt(item.qty)

	for line in totals.values():
		item = line["item"]
		uom = item.get("uom") or item.stock_uom
		mr.append("items", {
			"item_code": item.item_code,
			"item_name": item.item_name,
			"description": item.description or item.item_name,
			"qty": line["qty"],
			"uom": uom,
			"stock_uom": item.stock_uom or uom,
			"schedule_date": today(),
			"project": bom_doc.project or "",
		})

	return mr


@frappe.whitelist()
def make_purchase_order(sales_order):
	so = frappe.get_doc("Sales Order", sales_order)

	if not so.items:
		frappe.throw("Sales Order has no items to procure.")

	po = frappe.new_doc("Purchase Order")
	po.company = so.company
	po.project = so.project
	po.custom_types = so.custom_types or ""
	po.custom_vehicle_type = so.custom_vehicle_type or ""
	po.oil_gas_item = so.oil_gas_item or ""
	po.transaction_date = frappe.utils.today()
	po.schedule_date = frappe.utils.today()

	for si in so.items:
		uom = si.uom or frappe.db.get_value("Item", si.item_code, "stock_uom") or "Nos"
		po.append(
			"items",
			{
				"item_code": si.item_code,
				"item_name": si.item_name,
				"qty": si.qty or 1,
				"rate": si.rate,
				"uom": uom,
				"stock_uom": si.stock_uom or uom,
				"conversion_factor": si.conversion_factor or 1,
				"schedule_date": frappe.utils.today(),
			},
		)

	return po


@frappe.whitelist()
def create_project(project_name, customer=None, sales_order=None):
	frappe.log_error(title="create_project START", message=f"args: project_name={project_name}, sales_order={sales_order}")

	project = frappe.new_doc("Project")
	project.project_name = project_name
	project.customer = customer or ""

	so_fields = {}
	if sales_order:
		sales_order_doc = frappe.get_doc("Sales Order", sales_order)

		project.sales_order = sales_order

		for so_item in sales_order_doc.items:
			project.append("custom_project_items", {
				"item_code": so_item.item_code,
				"item_name": so_item.item_name,
				"amount": so_item.amount,
				"estimated_amount": 0,
			})

		if sales_order_doc.custom_types:
			so_fields["custom_types"] = sales_order_doc.custom_types
		if sales_order_doc.custom_vehicle_type:
			so_fields["custom_vehicle_type"] = sales_order_doc.custom_vehicle_type
		if sales_order_doc.oil_gas_item:
			so_fields["oil_gas_item"] = sales_order_doc.oil_gas_item

	project.insert(ignore_permissions=True)

	frappe.log_error(
		title="create_project END",
		message=f"project={project.name}, so_fields={so_fields}"
	)

	if so_fields:
		frappe.db.set_value("Project", project.name, so_fields)

	if sales_order:
		frappe.db.set_value("Sales Order", sales_order, "project", project.name)

	return project.name


@frappe.whitelist()
def get_child_items_for_parent_items(parent_item_codes):
	if isinstance(parent_item_codes, str):
		parent_item_codes = json.loads(parent_item_codes)

	result = []
	for parent_code in parent_item_codes:
		parent_doc = frappe.get_doc("Item", parent_code)
		item_group = parent_doc.item_group

		child_items = frappe.db.sql(
			"""
			SELECT item_code, item_name, stock_uom, item_group, description
			FROM `tabItem`
			WHERE item_group = %s
			  AND IFNULL(custom_parent_item, 0) = 0
			  AND disabled = 0
			  AND item_code != %s
			""",
			(item_group, parent_code),
			as_dict=True,
		)
		for ci in child_items:
			result.append(
				{
					"parent_item": parent_code,
					"item_code": ci.item_code,
					"item_name": ci.item_name,
					"uom": ci.stock_uom,
					"item_group": ci.item_group,
					"description": ci.description,
				}
			)

	return result



#Production Dashboard API

JOB_CARD_STATUS_ORDER = [
    "Open",
    "Work In Progress",
    "Material Transferred",
    "On Hold",
    "Completed",
]


@frappe.whitelist()
def get_production_dashboard_data(period="this_month", date_from=None, date_to=None, project=None, type=None, company=None):
    project = project or None
    type    = type or None
    company = company or None
    date_range = _resolve_period(period, date_from, date_to)

    job_card_summary, job_card_board = get_job_card_data(project)

    data = {
        "period_label":        date_range["label"],
        "project":             project,
        "type":                type,
        "company":             company,
        "pipeline_summary":    get_pipeline_summary(project, type, company),
        "vehicle_type_summary":get_vehicle_type_summary(company),
        "job_card_summary":    job_card_summary,
        "job_card_board":      job_card_board,
        "work_orders":         get_work_order_data(project, company),
        "ocs_board":           get_ocs_board(),
        "overdue_job_cards":   get_overdue_job_cards(project, company),
        "project_pipeline":    get_project_pipeline(type, company),
        "operation_load":      get_operation_load(project),
    }
    return data


def _resolve_period(period, date_from, date_to):
    today = getdate(nowdate())
    if period == "this_year":
        start, end, label = today.replace(month=1, day=1), today, "This Year"
    elif period == "last_month":
        first_this = today.replace(day=1)
        end = add_days(first_this, -1)
        start = end.replace(day=1)
        label = "Last Month"
    elif period == "custom" and date_from and date_to:
        start, end = getdate(date_from), getdate(date_to)
        label = f"{start} to {end}"
    else:
        start, end, label = today.replace(day=1), today, "This Month"
    return {"start": start, "end": end, "label": label}


def get_pipeline_summary(project=None, type=None, company=None):
    def count(doctype, filters=None):
        try:
            return frappe.db.count(doctype, filters or {})
        except Exception:
            return 0

    so_filters           = {"docstatus": 1}
    if company:
        so_filters["company"] = company
    ocs_filters          = {"docstatus": ["!=", 2], "status": ["not in", ["Cancelled"]]}
    bom_draft_filters    = {"docstatus": 0}
    wo_open_filters      = {"docstatus": 1, "status": ["in", ["Not Started", "In Process"]]}
    wo_completed_filters = {"docstatus": 1, "status": ["in", ["Completed", "Closed"]]}
    jc_filters           = {"docstatus": ["!=", 2], "status": ["not in", ["Completed", "Cancelled"]]}

    if company:
        # BOM, Work Order and Job Card carry the company; an OCS follows its Sales Order.
        for filters in (bom_draft_filters, wo_open_filters, wo_completed_filters, jc_filters):
            filters["company"] = company
        company_orders = frappe.db.get_all("Sales Order", filters={"company": company}, pluck="name")
        ocs_filters["sales_order"] = ["in", company_orders or [""]]

    if type:
        so_filters["custom_types"] = type

    if project:
        so_filters["project"]           = project
        ocs_filters["project"]          = project
        bom_draft_filters["project"]    = project
        wo_open_filters["project"]      = project
        wo_completed_filters["project"] = project
        jc_work_orders = frappe.db.get_all("Work Order", filters={"project": project}, pluck="name")
        jc_filters["work_order"] = ["in", jc_work_orders or [""]]

    return {
        "leads":                  count("Lead", {"company": company} if company else {}),
        "quotations":             count("Quotation", dict({"docstatus": ["!=", 2]}, **({"company": company} if company else {}))),
        "sales_orders":           count("Sales Order", so_filters),
        "ocs_open":               count("Order Confirmation Sheet", ocs_filters),
        "boms_in_design":         count("BOM", bom_draft_filters),
        "boms":                   count("BOM", dict({"docstatus": 1, "is_active": 1}, **({"company": company} if company else {}))),
        "work_orders_open":       count("Work Order", wo_open_filters),
        "work_orders_completed":  count("Work Order", wo_completed_filters),
        "job_cards_open":         count("Job Card", jc_filters),
    }


def get_vehicle_type_summary(company=None):
    company_condition = "AND so.company = %(company)s" if company else ""
    return frappe.db.sql(
        f"""
        SELECT
            IFNULL(so.custom_types, 'Unassigned') AS type_name,
            COUNT(so.name) AS count
        FROM `tabSales Order` so
        WHERE so.docstatus = 1
        AND so.custom_types IS NOT NULL
        AND so.custom_types != ''
        {company_condition}
        GROUP BY so.custom_types
        ORDER BY count DESC
        """,
        {"company": company} if company else {},
        as_dict=True,
    )


def get_job_card_data(project=None):
    if not frappe.db.table_exists("Job Card"):
        return {}, {}

    conditions = ["jc.docstatus != 2"]
    params = {}
    if project:
        conditions.append("wo.project = %(project)s")
        params["project"] = project

    rows = frappe.db.sql(
        """
        SELECT
            jc.name, jc.work_order, jc.operation, jc.workstation, jc.status,
            jc.for_quantity, jc.total_completed_qty,
            jc.expected_start_date, jc.expected_end_date,
            wo.production_item, wo.item_name AS wo_item_name,
            wo.project, p.project_name
        FROM `tabJob Card` jc
        LEFT JOIN `tabWork Order` wo ON wo.name = jc.work_order
        LEFT JOIN `tabProject` p     ON p.name  = wo.project
        WHERE {conditions}
        ORDER BY jc.expected_end_date ASC
        LIMIT 300
        """.format(conditions=" AND ".join(conditions)),
        params, as_dict=True,
    )

    summary = {s: 0 for s in JOB_CARD_STATUS_ORDER}
    board   = {s: [] for s in JOB_CARD_STATUS_ORDER}

    for jc in rows:
        status = jc.status or "Open"
        if status not in summary:
            summary[status] = 0
            board[status]   = []
        summary[status] += 1
        board[status].append(jc)

    return summary, board


def get_work_order_data(project=None, company=None):
    if not frappe.db.table_exists("Work Order"):
        return []

    conditions = ["wo.docstatus = 1"]
    params = {}
    if project:
        conditions.append("wo.project = %(project)s")
        params["project"] = project
    if company:
        conditions.append("wo.company = %(wo_company)s")
        params["wo_company"] = company

    rows = frappe.db.sql(
        """
        SELECT
            wo.name, wo.production_item, wo.item_name, wo.qty, wo.produced_qty,
            wo.status, wo.project, p.project_name, wo.planned_start_date,
            wo.sales_order, wo.bom_no
        FROM `tabWork Order` wo
        LEFT JOIN `tabProject` p ON p.name = wo.project
        WHERE {conditions}
        ORDER BY wo.planned_start_date DESC
        LIMIT 100
        """.format(conditions=" AND ".join(conditions)),
        params, as_dict=True,
    )

    for wo in rows:
        wo["percent_complete"] = round((flt(wo.produced_qty) / flt(wo.qty) * 100), 1) if wo.qty else 0

    return rows


def get_ocs_board():
    if not frappe.db.table_exists("Order Confirmation Sheet"):
        return {}
    rows = frappe.db.get_all(
        "Order Confirmation Sheet",
        filters={"docstatus": ["!=", 2]},
        fields=["name", "customer_name", "status", "vehicle_type", "date", "project", "sales_order"],
        order_by="date desc", limit_page_length=100,
    )
    board = {}
    for r in rows:
        board.setdefault(r.status or "Draft", []).append(r)
    return board


def get_overdue_job_cards(project=None, company=None):
    if not frappe.db.table_exists("Job Card"):
        return []

    conditions = [
        "jc.docstatus != 2",
        "jc.status NOT IN ('Completed', 'Cancelled')",
        "jc.expected_end_date IS NOT NULL",
        "jc.expected_end_date < %(today)s",
    ]
    params = {"today": nowdate()}
    if project:
        conditions.append("wo.project = %(project)s")
        params["project"] = project
    if company:
        conditions.append("wo.company = %(oc_company)s")
        params["oc_company"] = company

    return frappe.db.sql(
        """
        SELECT
            jc.name, jc.operation, jc.workstation, jc.status, jc.expected_end_date,
            wo.production_item, wo.item_name AS wo_item_name, wo.project
        FROM `tabJob Card` jc
        LEFT JOIN `tabWork Order` wo ON wo.name = jc.work_order
        WHERE {conditions}
        ORDER BY jc.expected_end_date ASC
        LIMIT 50
        """.format(conditions=" AND ".join(conditions)),
        params, as_dict=True,
    )


def _latest_by_project(doctype, projects, fields, filters):
	"""{project: latest row} for many projects in one query (newest first, as get_value picks)."""
	if not projects or not frappe.db.table_exists(doctype):
		return {}
	rows = frappe.get_all(doctype, filters={"project": ["in", projects], **filters},
		fields=["project", *fields], order_by="modified desc")
	latest = {}
	for row in rows:
		latest.setdefault(row.project, row)
	return latest


def get_project_pipeline(type=None, company=None):
	proj_filters = {"status": ["!=", "Cancelled"]}
	if company:
		proj_filters["company"] = company
	projects = frappe.db.get_all(
		"Project",
		filters=proj_filters,
		fields=["name", "project_name", "customer", "status"],
		order_by="creation desc",
		limit_page_length=100,
	)

	# A handful of queries for all projects instead of five per project.
	names = [p.name for p in projects]
	orders = _latest_by_project("Sales Order", names, ["name", "custom_quotation", "custom_types"], {"docstatus": 1})
	quotations = {order.custom_quotation for order in orders.values() if order.custom_quotation}
	vehicle_types = dict(frappe.get_all("Quotation", filters={"name": ["in", list(quotations)]},
		fields=["name", "custom_vehicle_type"], as_list=True)) if quotations else {}
	sheets = _latest_by_project("Order Confirmation Sheet", names, ["name"], {"docstatus": ["!=", 2]})
	boms = _latest_by_project("BOM", names, ["name", "docstatus"], {"docstatus": ["!=", 2]})
	work_orders = _latest_by_project("Work Order", names, ["name", "status", "produced_qty", "qty"], {"docstatus": 1})

	result = []
	for p in projects:
		so = orders.get(p.name)
		type_name = so.custom_types if so else None
		if type and type_name != type:
			continue
		ocs = sheets.get(p.name)
		bom = boms.get(p.name)
		wo = work_orders.get(p.name)

		# The furthest step reached decides the stage.
		stage = next(label for reached, label in (
			(wo and wo.status in ("Completed", "Closed"), "Completed"), (wo, "Production"), (bom, "Design"),
			(ocs, "Order Confirmation"), (so, "Sales Order"), (True, "Lead / Quotation")) if reached)

		result.append({
			"project":          p.name,
			"project_name":     p.project_name,
			"customer":         p.customer,
			"type_name":        type_name,
			"sales_order":      so.name if so else None,
			"vehicle_type":     vehicle_types.get(so.custom_quotation) if so and so.custom_quotation else None,
			"ocs":              ocs.name if ocs else None,
			"bom":              bom.name if bom else None,
			"bom_status":       ("Submitted" if bom.docstatus == 1 else "Draft") if bom else None,
			"work_order":       wo.name if wo else None,
			"wo_status":        wo.status if wo else None,
			"wo_percent":       round((flt(wo.produced_qty) / flt(wo.qty) * 100), 1) if wo and wo.qty else 0,
			"stage":            stage,
		})
	return result


def get_operation_load(project=None):
    if not frappe.db.table_exists("Job Card"):
        return []

    conditions = ["jc.docstatus != 2", "jc.status NOT IN ('Completed', 'Cancelled')"]
    params = {}
    if project:
        conditions.append("wo.project = %(project)s")
        params["project"] = project

    return frappe.db.sql(
        """
        SELECT
            jc.operation, jc.workstation,
            COUNT(*) AS job_count,
            SUM(jc.for_quantity) AS total_qty
        FROM `tabJob Card` jc
        LEFT JOIN `tabWork Order` wo ON wo.name = jc.work_order
        WHERE {conditions}
        GROUP BY jc.operation, jc.workstation
        ORDER BY job_count DESC
        LIMIT 20
        """.format(conditions=" AND ".join(conditions)),
        params, as_dict=True,
    )
