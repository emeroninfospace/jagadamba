"""Cutting list on BOM lines. A line can carry the part's Length, Width, Thickness (mm) and
Pieces; its Unit Weight is then worked out and its Qty follows:

- plate/sheet (length, width and thickness): L x W x T x 7.85e-6 kg;
- section, pipe or bar (length only): length / 1000 x the Item's Unit Weight (kg per metre);
- otherwise the Unit Weight typed on the line is used.

Qty is Pieces x Unit Weight for weight UOMs (Kg, Tonne) and Pieces for count UOMs (Nos, Set...).
Thickness falls back to the Item's Size T. Only BOMs whose Type has BOM Cutting List (Trailers)."""
import frappe
from frappe.utils import cint, flt

STEEL_DENSITY = 7.85e-6  # kg per mm3
# Weight UOMs and their factor from kg.
WEIGHT_UOMS = {"kg": 1, "kgs": 1, "kilogram": 1, "tonne": 0.001, "ton": 0.001, "mt": 0.001}


def unit_weight(length, width, thickness, kg_per_metre):
	if length and width and thickness:
		return length * width * thickness * STEEL_DENSITY
	if length and kg_per_metre:
		return length / 1000 * kg_per_metre
	return 0


def line_quantity(item, uom, length, width, thickness, pieces, typed_weight):
	"""(unit weight in kg, qty) for one line, or None when the line has no pieces."""
	pieces = flt(pieces)
	if not pieces:
		return None
	weight = unit_weight(flt(length), flt(width), flt(thickness) or flt(item.get("custom_size_t")),
		flt(item.get("custom_unit_weight"))) or flt(typed_weight)
	factor = WEIGHT_UOMS.get((uom or "").strip().lower())
	if factor is None:
		return weight, pieces
	return weight, (pieces * weight * factor) if weight else None


def _item_data(item_codes):
	if not item_codes:
		return {}
	rows = frappe.get_all("Item", filters={"name": ["in", list(item_codes)]},
		fields=["name", "custom_unit_weight", "custom_size_t"])
	return {row.name: row for row in rows}


def uses_cutting_list(bom_type):
	return bool(bom_type) and bool(cint(frappe.get_cached_value("Type", bom_type, "bom_cutting_list")))


def apply_cutting_list(doc, method=None):
	"""BOM before_validate, so ERPNext's cost and exploded-item calculation use the new quantities."""
	doc.custom_cutting_list = int(uses_cutting_list(doc.get("custom_types")))
	if not doc.custom_cutting_list:
		return
	rows = [row for row in doc.get("items") or [] if flt(row.get("custom_pieces"))]
	items = _item_data({row.item_code for row in rows if row.item_code})
	for row in rows:
		result = line_quantity(items.get(row.item_code, {}), row.uom or row.stock_uom, row.get("custom_length"),
			row.get("custom_width"), row.get("custom_thickness"), row.custom_pieces, row.get("custom_unit_weight"))
		if not result:
			continue
		weight, qty = result
		row.custom_unit_weight = flt(weight, 3)
		if qty is not None:
			row.qty = flt(qty, row.precision("qty"))
	total = 0
	for row in doc.get("items") or []:
		factor = WEIGHT_UOMS.get((row.uom or row.stock_uom or "").strip().lower())
		if factor:
			total += flt(row.qty) / factor
	doc.custom_total_weight = flt(total, 3)


@frappe.whitelist()
def get_line_quantity(item_code, uom=None, length=0, width=0, thickness=0, pieces=0, unit_weight=0):
	"""Live calculation for the BOM form; the same rules run again on save."""
	if not frappe.has_permission("BOM", "write"):
		frappe.throw(frappe._("Not permitted"), frappe.PermissionError)
	item = _item_data({item_code}).get(item_code, {}) if item_code else {}
	result = line_quantity(item, uom, length, width, thickness, pieces, unit_weight)
	if not result:
		return None
	weight, qty = result
	return {"unit_weight": flt(weight, 3), "qty": qty}
