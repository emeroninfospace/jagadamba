"""What a sub-assembly line's BOM holds, for the BOM Item row form: its materials (item code and
description) and its documents, being files attached to that BOM and its drawings (the BOM's
Drawing and any Documents record pointing at the BOM) with their attachments."""
import frappe
from frappe.utils import strip_html


@frappe.whitelist()
def get_sub_assembly_details(bom_no):
	bom = frappe.get_doc("BOM", bom_no)
	bom.check_permission("read")
	return {
		"bom": bom.name,
		"item": bom.item,
		"quantity": bom.quantity,
		"materials": [
			{
				"item_code": row.item_code,
				"description": " ".join(strip_html(row.description or row.item_name or "").split()),
				"bom_no": row.bom_no or "",
			}
			for row in bom.get("items") or []
		],
		"documents": get_documents(bom),
	}


def get_documents(bom):
	documents = [
		{"label": row.file_name or row.file_url.rsplit("/", 1)[-1], "url": row.file_url, "source": "BOM"}
		for row in frappe.get_all(
			"File",
			filters={"attached_to_doctype": "BOM", "attached_to_name": bom.name, "is_folder": 0},
			fields=["file_name", "file_url"],
			order_by="creation",
		)
		if row.file_url
	]
	drawings = [bom.get("custom_drawing")] if bom.get("custom_drawing") else []
	if frappe.db.table_exists("Documents"):
		drawings += frappe.get_all("Documents", filters={"bom": bom.name, "docstatus": ["<", 2]}, pluck="name")
	roles = set(frappe.get_roles())
	for name in dict.fromkeys(drawings):
		if not frappe.db.exists("Documents", name) or not frappe.has_permission("Documents", "read", name):
			continue
		drawing = frappe.get_doc("Documents", name)
		title = " ".join(filter(None, [drawing.name, drawing.get("drawing_no"),
			drawing.get("revision_no") and f"Rev {drawing.revision_no}"]))
		documents.append({"label": title, "url": f"/app/documents/{drawing.name}", "source": "Drawing"})
		for row in drawing.get("drawing_attachments") or []:
			# A drawing file can be limited to one role.
			if row.file and (not row.get("role") or row.role in roles):
				label = row.file_name or row.description or row.file.rsplit("/", 1)[-1]
				documents.append({"label": label, "url": row.file, "source": drawing.name})
	return documents
