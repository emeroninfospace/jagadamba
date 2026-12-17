// BOM list: the item's Description as plain text (it is stored as formatted HTML), shortened,
// with the full text on hover. Extends ERPNext's own BOM list settings.
frappe.listview_settings["BOM"] = frappe.listview_settings["BOM"] || {};
frappe.listview_settings["BOM"].formatters = Object.assign(frappe.listview_settings["BOM"].formatters || {}, {
	custom_item_description(value) {
		const text = frappe.utils.html2text(value || "").replace(/\s+/g, " ").trim();
		if (!text) return "";
		const short = text.length > 60 ? text.slice(0, 57) + "…" : text;
		return `<span title="${frappe.utils.escape_html(text)}">${frappe.utils.escape_html(short)}</span>`;
	},
});
