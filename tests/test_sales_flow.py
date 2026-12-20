"""Isolated regression tests; run python -m unittest discover -s tests -v."""
import importlib.util
import sys
import types
import unittest
from unittest.mock import Mock, patch

if importlib.util.find_spec("frappe") is None:
	frappe = types.ModuleType("frappe")
	frappe.whitelist = lambda: lambda f: f
	frappe._ = lambda message: message
	frappe.session = types.SimpleNamespace(user="tester@example.com")
	frappe.db = Mock()
	frappe.db.get_single_value = Mock(return_value="")
	frappe.get_doc = Mock()
	def throw(message):
		raise ValueError(message)
	frappe.throw = throw
	utils = types.ModuleType("frappe.utils")
	utils.flt = lambda value, precision=None: round(float(value or 0), precision) if precision is not None else float(value or 0)
	utils.cint = lambda value: int(value or 0)
	utils.strip_html = lambda text: __import__("re").sub(r"<[^>]*>", "", text or "")
	frappe.get_cached_doc = Mock()
	utils.today = lambda: "2026-10-12"
	utils.getdate = utils.nowdate = utils.add_days = utils.add_months = utils.fmt_money = lambda *args, **kwargs: None
	utils.get_fullname = lambda user: "Tester"
	model = types.ModuleType("frappe.model")
	naming = types.ModuleType("frappe.model.naming")
	naming.getseries = Mock()
	frappe.has_permission = Mock(return_value=True)
	frappe.PermissionError = PermissionError
	sys.modules.update({"frappe": frappe, "frappe.utils": utils, "frappe.model": model, "frappe.model.naming": naming})

from jagadamba.jagadamba.overrides import opportunity_overrides as opportunity
from jagadamba.jagadamba.overrides import quotation_overrides as quotation
from jagadamba.jagadamba.overrides import sales_order_overrides as sales_order
from jagadamba.jagadamba.pricing import calculate_oil_gas_pricing


class Doc(dict):
	def set(self, key, value):
		self[key] = value
	def is_new(self):
		return bool(self.get("__islocal"))
	def precision(self, field):
		return 2
	def __getattr__(self, key):
		return self.get(key)
	def __setattr__(self, key, value):
		self[key] = value


class PricingTests(unittest.TestCase):
	def setUp(self):
		self.config = patch("jagadamba.jagadamba.type_settings.get_configuration", side_effect=lambda name: {"enable_estimation": int(name == "Oil & Gas")})
		self.config.start()
		self.addCleanup(self.config.stop)
	def test_sales_order_formula_uses_net_total(self):
		doc = Doc(doctype="Sales Order", custom_enable_estimation=1, custom_types="Oil & Gas", custom_sale_value_without_tax="1000",
			custom_vat_percent="5", custom_tax_percent="2", net_total="600")
		sales_order.validate(doc)
		self.assertEqual(doc.custom_total_estimated_value, 600)
		self.assertEqual(doc.custom_vat_amount, 50)
		self.assertEqual(doc.custom_tax_amount, 21)
		self.assertEqual(doc.custom_total_quoted_value, 1071)
		self.assertEqual(doc.custom_net_profit, 400)

	def costing(self, **values):
		rows = [(10, 5000), (1, 1000), (1000, 20), (1, 10000), (10, 250), (7.5, 100)]
		data = dict(doctype="Quotation", custom_types="Oil & Gas", net_total=85750,
			custom_costing=[Doc(qty=qty, rate=rate) for qty, rate in rows])
		data.update(values)
		return Doc(data)

	def test_quotation_costing_sheet_example(self):
		doc = self.costing()
		quotation.validate(doc)
		self.assertEqual([row.amount for row in doc.custom_costing], [50000, 1000, 20000, 10000, 2500, 750])
		self.assertEqual(doc.custom_total_estimated_value, 84250)
		self.assertEqual(doc.custom_net_profit, 1500)

	def test_quotation_profit_follows_items_net_total_only(self):
		doc = self.costing(net_total=90000, custom_vat_percent=5, custom_tax_percent=10)
		quotation.validate(doc)
		self.assertEqual(doc.custom_net_profit, 5750)
		self.assertIsNone(doc.custom_total_quoted_value)
		self.assertIsNone(doc.custom_vat_amount)

	def test_quotation_without_costing_type_is_untouched(self):
		doc = self.costing(custom_types="Trading")
		quotation.validate(doc)
		self.assertEqual(doc.custom_enable_estimation, 0)
		self.assertIsNone(doc.custom_total_estimated_value)
		self.assertIsNone(doc.custom_costing[0].amount)

	def test_quotation_costing_description_is_plain_text(self):
		doc = self.costing(custom_costing=[Doc(item="LAB", description="<div><p>Welding &amp; fit-up</p></div>", qty=1, rate=1)])
		with patch.object(quotation.frappe, 'get_all', return_value=[], create=True):
			quotation.validate(doc)
		self.assertEqual(doc.custom_costing[0].description, "Welding & fit-up")

	def test_quotation_costing_rejects_stock_items(self):
		doc = self.costing(custom_costing=[Doc(item="PLATE", qty=1, rate=1), Doc(item="LAB", qty=1, rate=1)])
		with patch.object(quotation.frappe, 'get_all', return_value=["PLATE"], create=True) as get_all:
			with self.assertRaises(ValueError) as error:
				quotation.validate(doc)
		self.assertIn("PLATE", str(error.exception))
		self.assertEqual(get_all.call_args.kwargs['filters'], {"name": ["in", ["LAB", "PLATE"]], "is_stock_item": 1})

	def test_quotation_costing_rejects_bad_numbers(self):
		doc = self.costing(custom_costing=[Doc(qty="abc", rate=1)])
		with self.assertRaises(ValueError):
			quotation.validate(doc)

	def test_zero_vat_is_a_valid_value(self):
		doc = Doc(doctype="Quotation", custom_enable_estimation=1, custom_types="Oil & Gas", custom_sale_value_without_tax=100,
			custom_vat_percent=0, custom_tax_percent=2, net_total=70)
		calculate_oil_gas_pricing(doc)
		self.assertEqual(doc.custom_vat_amount, 0)
		self.assertEqual(doc.custom_total_quoted_value, 102)

	def test_missing_values_do_not_raise(self):
		doc = Doc(doctype="Quotation", custom_enable_estimation=1, custom_types="Oil & Gas")
		calculate_oil_gas_pricing(doc)
		self.assertEqual(doc.custom_total_quoted_value, 0)

	def test_non_oil_gas_is_untouched(self):
		doc = Doc(custom_types="Trading", custom_total_quoted_value=123)
		calculate_oil_gas_pricing(doc)
		self.assertEqual(doc, {"custom_types": "Trading", "custom_total_quoted_value": 123})

	def test_negative_values_retain_existing_formula(self):
		doc = Doc(doctype="Quotation", custom_enable_estimation=1, custom_types="Oil & Gas", custom_sale_value_without_tax=-100,
			custom_vat_percent=5, custom_tax_percent=2, net_total=0)
		calculate_oil_gas_pricing(doc)
		self.assertAlmostEqual(doc.custom_total_quoted_value, -107.1)


class RevisionTests(unittest.TestCase):
	def test_note_requires_write_permission_before_db_write(self):
		doc = Doc(check_permission=Mock(side_effect=PermissionError), db_set=Mock())
		with patch.object(quotation.frappe, "get_doc", return_value=doc):
			with self.assertRaises(PermissionError):
				quotation.log_revision_note("Q-001", "Note")
		doc.db_set.assert_not_called()

	def test_note_uses_locked_document_and_existing_history(self):
		doc = Doc(revision_number="Rev 02", revision_history="Previous entry", status="Open",
			check_permission=Mock(), db_set=Mock())
		with patch.object(quotation.frappe, "get_doc", return_value=doc) as getter, \
			patch.object(quotation.frappe.db, "get_value") as query, \
			patch.object(quotation, "get_fullname", return_value="Tester"), \
			patch.object(quotation, "today", return_value="2026-10-12"):
			self.assertTrue(quotation.log_revision_note("Q-001", "  Updated scope  "))
		getter.assert_called_once_with("Quotation", "Q-001", for_update=True)
		doc.check_permission.assert_called_once_with("write")
		query.assert_not_called()
		doc.db_set.assert_called_once_with("revision_history",
			"Previous entry\nRev 02 | 2026-10-12 | Tester | Open | Updated scope", update_modified=False)

	def test_blank_note_rejected_without_document_lookup(self):
		with patch.object(quotation.frappe, "get_doc") as getter, \
			patch.object(quotation.frappe, "throw", side_effect=ValueError):
			for note in (None, "", "  ", 12):
				with self.assertRaises(ValueError):
					quotation.log_revision_note("Q-001", note)
		getter.assert_not_called()


class MappingTests(unittest.TestCase):
	def test_opportunity_preserves_different_explicit_type(self):
		doc = Doc(opportunity_from="Lead", party_name="L-001", custom_types="Trading")
		with patch.object(opportunity.frappe.db, "get_value", return_value=Doc(doctype="Quotation", custom_enable_estimation=1, custom_types="Oil & Gas", oil_gas_item="PIPE")):
			opportunity.before_insert(doc)
		self.assertIsNone(doc.custom_finished_item)

	def test_quotation_preserves_different_explicit_type(self):
		doc = Doc(opportunity="OPP-001", custom_types="Trailers")
		with patch.object(quotation.frappe.db, "get_value", return_value=Doc(doctype="Quotation", custom_enable_estimation=1, custom_types="Oil & Gas", custom_finished_item="PIPE")):
			quotation._copy_type_fields_from_opportunity(doc)
		self.assertIsNone(doc.oil_gas_item)

	def test_quotation_copies_matching_source_fields(self):
		doc = Doc(opportunity="OPP-001")
		with patch.object(quotation.frappe.db, "get_value", return_value=Doc(doctype="Quotation", custom_enable_estimation=1, custom_types="Oil & Gas", custom_finished_item="PIPE")):
			quotation._copy_type_fields_from_opportunity(doc)
		self.assertEqual(doc.custom_types, "Oil & Gas")
		self.assertEqual(doc.oil_gas_item, "PIPE")


class LeadStatusTests(unittest.TestCase):
	def test_quotation_for_leads_customer_keeps_the_lead(self):
		doc = Doc(quotation_to="Lead", party_name="CRM-LEAD-1")
		with patch.object(quotation.frappe.db, "get_value", return_value="Acme LLC"):
			quotation._fix_quotation_to_from_lead(doc)
		self.assertEqual((doc.quotation_to, doc.party_name, doc.enquiry_reference), ("Customer", "Acme LLC", "CRM-LEAD-1"))

	def run_update(self, statuses, current="Open", **values):
		doc = Doc(quotation_to="Customer", party_name="Acme LLC", enquiry_reference="CRM-LEAD-1", **values)
		lead = Mock()
		with patch.object(quotation.frappe.db, "get_value", return_value=current), \
			patch.object(quotation.frappe.db, "set_value") as write, \
			patch.object(quotation.frappe, "get_all", create=True, return_value=statuses) as get_all, \
			patch.object(quotation.frappe, "get_doc", return_value=lead):
			quotation.update_referenced_lead(doc)
		return write, lead, get_all

	def test_open_quotation_sets_lead_to_quotation(self):
		write, _, get_all = self.run_update(["Open"])
		write.assert_called_once_with("Lead", "CRM-LEAD-1", "status", "Quotation")
		self.assertEqual(get_all.call_args.kwargs["filters"], {"enquiry_reference": "CRM-LEAD-1", "docstatus": 1})

	def test_any_live_quotation_wins_over_lost_ones(self):
		write, _, _ = self.run_update(["Lost", "Ordered"])
		write.assert_called_once_with("Lead", "CRM-LEAD-1", "status", "Quotation")

	def test_all_lost_sets_lost_quotation(self):
		write, _, _ = self.run_update(["Lost"], current="Quotation")
		write.assert_called_once_with("Lead", "CRM-LEAD-1", "status", "Lost Quotation")

	def test_no_live_quotation_falls_back_to_erpnext_rules(self):
		write, lead, _ = self.run_update([], current="Quotation")
		write.assert_not_called()
		lead.set_status.assert_called_once_with(update=True)

	def test_converted_and_do_not_contact_leads_are_left_alone(self):
		for current in ("Converted", "Do Not Contact"):
			write, lead, _ = self.run_update(["Open"], current=current)
			write.assert_not_called()
			lead.set_status.assert_not_called()

	def test_quotation_addressed_to_the_lead_is_left_to_erpnext(self):
		doc = Doc(quotation_to="Lead", party_name="CRM-LEAD-1", enquiry_reference="CRM-LEAD-1")
		with patch.object(quotation.frappe.db, "set_value") as write:
			quotation.update_referenced_lead(doc)
		write.assert_not_called()


class SalesOrderPricingTests(unittest.TestCase):
	def order(self, **values):
		data = dict(doctype="Sales Order", custom_enable_estimation=1, custom_types="Fabrication", net_total=84250,
			custom_sale_value_without_tax=85750, custom_vat_percent=5, custom_tax_percent=10)
		data.update(values)
		return Doc(data)

	def test_requirement_example(self):
		doc = self.order()
		calculate_oil_gas_pricing(doc)
		self.assertEqual(doc.custom_total_estimated_value, 84250)
		self.assertEqual(doc.custom_net_profit, 1500)
		self.assertEqual(doc.custom_vat_amount, 4287.50)
		self.assertEqual(doc.custom_tax_amount, 9003.75)
		self.assertEqual(doc.custom_total_quoted_value, 99041.25)

	def test_non_compound_tax_is_selectable(self):
		doc = self.order(custom_tax_basis="Sale Value")
		calculate_oil_gas_pricing(doc)
		self.assertEqual(doc.custom_tax_amount, 8575)

	def test_invalid_rates_are_rejected(self):
		for rate in [-1, 101, float('nan'), 'abc']:
			with self.subTest(rate=rate), self.assertRaises(ValueError):
				calculate_oil_gas_pricing(self.order(custom_vat_percent=rate))

	def test_type_configuration_overrides_tampered_client_flag(self):
		doc = self.order()
		with patch.object(quotation.frappe, 'get_cached_doc', return_value=Doc(enable_estimation=0)):
			sales_order.validate(doc)
		self.assertEqual(doc.custom_enable_estimation, 0)
		self.assertIsNone(doc.custom_total_quoted_value)


class LayoutTests(unittest.TestCase):
	def load(self, name):
		import json
		from pathlib import Path
		data = json.loads(Path(f'jagadamba/jagadamba/custom/{name}.json').read_text())
		order = json.loads(next(p['value'] for p in data['property_setters'] if p['property'] == 'field_order'))
		return {f['fieldname']: f for f in data['custom_fields']}, order

	def test_quotation_layout_and_additional_items_follow_items(self):
		from jagadamba.patches.setup_estimation import REMOVED_QUOTATION_FIELDS
		fields, order = self.load('quotation')
		self.assertEqual(len(order), len(set(order)))
		self.assertFalse(set(REMOVED_QUOTATION_FIELDS) & (set(fields) | set(order)))
		self.assertEqual(set(fields) - set(order), set())
		self.assertEqual(order[order.index('items') + 1:order.index('items') + 3], ['custom_section_break_xuxav', 'custom_additional_items'])
		self.assertEqual(fields['custom_additional_items']['depends_on'], 'eval:doc.custom_show_additional_items')
		for field in fields.values():
			if field.get('insert_after'):
				self.assertIn(field['insert_after'], order)

	def test_quotation_totals_read_across_three_columns(self):
		fields, order = self.load('quotation')
		section = order[order.index('totals'):order.index('section_break_44')]
		self.assertEqual(section, ['totals', 'base_grand_total', 'grand_total', 'disable_rounded_total',
			'column_break3', 'base_rounding_adjustment', 'rounding_adjustment',
			'custom_column_break_totals', 'base_rounded_total', 'rounded_total', 'base_in_words', 'in_words'])
		self.assertEqual(fields['custom_column_break_totals']['fieldtype'], 'Column Break')

	def test_quotation_costing_is_type_driven_and_kept_off_prints(self):
		from jagadamba.patches.setup_estimation import REMOVED_QUOTATION_PRICING_FIELDS
		fields, order = self.load('quotation')
		costing = order[order.index('custom_section_break_xjxuo'):order.index('items_section')]
		self.assertEqual(costing, ['custom_section_break_xjxuo', 'custom_costing', 'custom_oil_gas_pricing_section',
			'custom_total_estimated_value', 'custom_column_break_og1', 'custom_net_profit'])
		for name in costing:
			if fields[name]['fieldtype'] != 'Column Break':
				self.assertEqual(fields[name]['depends_on'], 'eval:doc.custom_enable_estimation', name)
		for name in ('custom_costing', 'custom_total_estimated_value', 'custom_net_profit'):
			self.assertEqual(fields[name]['print_hide'], 1, name)
		self.assertEqual(fields['custom_costing']['options'], 'Quotation Cost Estimate')
		self.assertEqual(fields['custom_enable_estimation']['hidden'], 1)
		self.assertFalse(set(REMOVED_QUOTATION_PRICING_FIELDS) & (set(fields) | set(order)))

	def test_sales_order_pricing_is_type_driven(self):
		fields, order = self.load('sales_order')
		self.assertEqual(fields['custom_oil_gas_pricing_section']['depends_on'], 'eval:doc.custom_enable_estimation')
		self.assertNotIn('custom_estimation_cost_source', fields)
		for field in fields.values():
			if field.get('insert_after'):
				self.assertIn(field['insert_after'], order)

	def test_lead_technical_sections_follow_job_item(self):
		fields, order = self.load('lead')
		self.assertEqual(fields['equipment_type']['options'].split('\n')[1:], ['Pressure Vessel', 'Reactor', 'Storage Tank',
			'Skid Package', 'Piping', 'Heat Exchanger', 'Base Frame', 'API 650 Tank', 'DNV Skid', 'Other'])
		self.assertEqual(order[order.index('equipment_section') + 1], 'equipment_type')
		for name in ('equipment_section', 'technical_specs_section', 'requirements_section'):
			self.assertEqual(fields[name]['depends_on'], 'eval:doc.custom_show_job_item')
		self.assertEqual(order[order.index('custom_types') - 1], 'custom_column_break_lead_type')
		breaks = ['column_break_1', 'col_break123', 'custom_column_break_lead_type', 'enquiry_details_section']
		columns, start = [], 0
		for name in breaks:
			columns.append(order[start:order.index(name)])
			start = order.index(name) + 1
		self.assertEqual(columns[0][-5:], ['custom_customers', 'first_name', 'middle_name', 'last_name', 'lead_name'])
		self.assertEqual(columns[1][:3], ['company', 'lead_owner', 'source'])
		self.assertEqual(columns[2][:3], ['status', 'type', 'request_type'])
		self.assertEqual([f for f in columns[3] if not f.startswith(('custom_show', 'custom_enable', 'custom_finished'))],
			['custom_types', 'custom_vehicle_type', 'oil_gas_item'])
		for field in fields.values():
			self.assertIn(field['insert_after'], order, field['fieldname'])
		self.assertEqual(order[order.index('oil_gas_item') - 1], 'custom_vehicle_type')


class SetupTests(unittest.TestCase):
	def test_setup_marker_preserves_admin_changes_on_repeat_migrate(self):
		from jagadamba.patches import setup_estimation
		api = setup_estimation.frappe
		with patch.object(api.db, 'exists', return_value=True), patch.object(api.db, 'set_value') as write, \
			patch.object(api, 'delete_doc', create=True) as delete, \
			patch.object(setup_estimation.customizations, 'sync') as sync:
			setup_estimation.execute()
		sync.assert_called_once_with()
		write.assert_not_called()
		delete.assert_not_called()

	def test_type_flags_only_written_to_fields_the_doctype_has(self):
		from jagadamba.patches import setup_estimation
		api = setup_estimation.frappe
		meta = Mock(has_field=lambda key: key != 'custom_enable_estimation')
		with patch.object(api.db, 'exists', side_effect=lambda dt, name: dt != 'Patch Log'), \
			patch.object(api.db, 'set_value') as write, \
			patch.object(api, 'clear_document_cache', create=True), \
			patch.object(api, 'get_meta', return_value=meta, create=True), \
			patch.object(api, 'get_all', return_value=['Oil & Gas'], create=True), \
			patch.object(setup_estimation, 'get_configuration', return_value={'enable_estimation': 1, 'show_job_item': 1}), \
			patch.object(api, 'get_doc', return_value=Mock()) as log:
			setup_estimation._setup_type_configuration()
		document_writes = [c for c in write.call_args_list if c.args[0] != 'Type']
		self.assertEqual(len(document_writes), 4)
		for call in write.call_args_list:
			self.assertFalse(call.kwargs['update_modified'])
		for call in document_writes:
			self.assertEqual(call.args[2], {'custom_show_job_item': 1})
		log.assert_called_once_with({'doctype': 'Patch Log', 'patch': setup_estimation.MARKER})

	def test_removes_quotation_estimation_fields_once(self):
		from jagadamba.patches import setup_estimation
		api = setup_estimation.frappe
		existing = {'Custom Field': {'Quotation-custom_vat_percent', 'Quotation-custom_estimation_items'}, 'DocType': {'Estimation Cost Code'}}
		# custom_vat_percent belongs to the Costing sheet now and must survive the cleanup.
		with patch.object(api.db, 'exists', side_effect=lambda dt, name: isinstance(name, str) and name in existing.get(dt, set())), \
			patch.object(api, 'delete_doc', create=True) as delete, \
			patch.object(api, 'clear_cache', create=True), \
			patch.object(api, 'get_doc', return_value=Mock()) as log:
			setup_estimation._remove_quotation_estimation()
		deleted = {c.args[:2] for c in delete.call_args_list}
		self.assertEqual(deleted, {('Custom Field', 'Quotation-custom_estimation_items'), ('DocType', 'Estimation Cost Code')})
		log.assert_called_once_with({'doctype': 'Patch Log', 'patch': setup_estimation.REMOVE_QUOTATION_ESTIMATION_MARKER})


	def test_removes_unused_layout_fields_once(self):
		from jagadamba.patches import setup_estimation
		api = setup_estimation.frappe
		existing = {'Custom Field': {'Sales Order-custom_column_break_7ozif', 'Quotation-custom_estimation_tab'}}
		with patch.object(api.db, 'exists', side_effect=lambda dt, name: isinstance(name, str) and name in existing.get(dt, set())), \
			patch.object(api, 'delete_doc', create=True) as delete, \
			patch.object(api, 'clear_cache', create=True), \
			patch.object(api, 'get_doc', return_value=Mock()) as log:
			setup_estimation._remove_layout_fields()
		deleted = {c.args[:2] for c in delete.call_args_list}
		self.assertEqual(deleted, {('Custom Field', 'Sales Order-custom_column_break_7ozif'), ('Custom Field', 'Quotation-custom_estimation_tab')})
		log.assert_called_once_with({'doctype': 'Patch Log', 'patch': setup_estimation.FORM_CLEANUP_MARKER})

	def test_quotation_costing_enabled_once_for_oil_and_gas(self):
		from jagadamba.patches import setup_estimation
		api = setup_estimation.frappe
		with patch.object(api.db, 'exists', side_effect=lambda dt, name: dt == 'Type'), \
			patch.object(api.db, 'set_value') as write, \
			patch.object(api, 'clear_document_cache', create=True), \
			patch.object(api, 'get_doc', return_value=Mock()) as log:
			setup_estimation._enable_quotation_costing()
		write.assert_called_once_with('Type', 'Oil & Gas', 'enable_estimation', 1, update_modified=False)
		log.assert_called_once_with({'doctype': 'Patch Log', 'patch': setup_estimation.QUOTATION_COSTING_MARKER})

	def test_removes_quotation_pricing_fields_once(self):
		from jagadamba.patches import setup_estimation
		api = setup_estimation.frappe
		existing = {'Custom Field': {'Quotation-custom_vat_percent', 'Quotation-custom_net_profit'}}
		with patch.object(api.db, 'exists', side_effect=lambda dt, name: isinstance(name, str) and name in existing.get(dt, set())), \
			patch.object(api, 'delete_doc', create=True) as delete, \
			patch.object(api, 'clear_cache', create=True), \
			patch.object(api, 'get_doc', return_value=Mock()) as log:
			setup_estimation._remove_quotation_pricing()
		self.assertEqual({c.args[:2] for c in delete.call_args_list}, {('Custom Field', 'Quotation-custom_vat_percent')})
		log.assert_called_once_with({'doctype': 'Patch Log', 'patch': setup_estimation.REMOVE_QUOTATION_PRICING_MARKER})

	def test_auto_item_code_enabled_once_for_trailers(self):
		from jagadamba.patches import setup_estimation
		api = setup_estimation.frappe
		with patch.object(api.db, 'exists', side_effect=lambda dt, name: dt == 'Type'), \
			patch.object(api.db, 'set_value') as write, \
			patch.object(api, 'clear_document_cache', create=True), \
			patch.object(api, 'get_doc', return_value=Mock()) as log:
			setup_estimation._enable_auto_item_code()
		write.assert_called_once_with('Type', 'Trailers', 'auto_item_code', 1, update_modified=False)
		log.assert_called_once_with({'doctype': 'Patch Log', 'patch': setup_estimation.AUTO_ITEM_CODE_MARKER})

	def test_item_classification_backfilled_once(self):
		from jagadamba.patches import setup_estimation
		api = setup_estimation.frappe
		with patch.object(api.db, 'exists', return_value=False), patch.object(api.db, 'sql') as sql, \
			patch.object(api, 'get_doc', return_value=Mock()) as log:
			setup_estimation._fill_item_classification()
		self.assertEqual(sql.call_count, 2)
		self.assertIn("custom_item_code_prefix", sql.call_args_list[1].args[0])
		log.assert_called_once_with({'doctype': 'Patch Log', 'patch': setup_estimation.ITEM_CLASSIFICATION_MARKER})

	def test_item_form_puts_classification_first(self):
		import json
		from pathlib import Path
		data = json.loads(Path('jagadamba/jagadamba/custom/item.json').read_text())
		order = json.loads(next(p['value'] for p in data['property_setters'] if p['property'] == 'field_order'))
		self.assertEqual(order[order.index('custom_types'):order.index('column_break0') + 3],
			['custom_types', 'custom_auto_item_code', 'custom_sales_item', 'custom_material_category', 'custom_mat_group', 'item_group',
				'column_break0', 'item_code', 'item_name'])
		self.assertEqual(order[order.index('item_name') + 1:order.index('item_name') + 3], ['custom_design_item', 'custom_finished_item'])
		fields = {f['fieldname']: f for f in data['custom_fields']}
		for name in ('custom_material_category', 'custom_mat_group', 'custom_design_item', 'custom_finished_item'):
			self.assertEqual(fields[name]['depends_on'], 'eval:doc.custom_auto_item_code && !doc.custom_sales_item')
		self.assertEqual((fields['custom_design_item']['fieldtype'], fields['custom_design_item']['options']), ('Link', 'Item'))
		self.assertEqual(fields['custom_auto_item_code']['fetch_from'], 'custom_types.auto_item_code')
		for field in fields.values():
			self.assertIn(field['insert_after'], order, field['fieldname'])

	def test_removed_layout_fields_are_gone_from_fixtures(self):
		import json

		from jagadamba.patches import setup_estimation
		files = {'Quotation': 'quotation', 'Sales Order': 'sales_order', 'Lead': 'lead'}
		for doctype, fieldname in setup_estimation.REMOVED_LAYOUT_FIELDS:
			with open(f'jagadamba/jagadamba/custom/{files[doctype]}.json') as handle:
				self.assertNotIn(f'"{fieldname}"', handle.read(), fieldname)


class TypeConfigurationTests(unittest.TestCase):
	def test_finished_item_group_falls_back_to_settings_default(self):
		from jagadamba.jagadamba import type_settings
		api = type_settings.frappe
		with patch.object(api.db, 'get_single_value', return_value='Assemblies'), \
			patch.object(api, 'get_cached_doc', return_value=Doc(show_additional_items=1)):
			self.assertEqual(type_settings.get_configuration('Any Type')['finished_item_group'], 'Assemblies')
			self.assertEqual(type_settings.get_configuration('Any Type')['show_additional_items'], 1)
			self.assertEqual(type_settings.get_configuration(None)['finished_item_group'], 'Assemblies')
			self.assertEqual(type_settings.get_configuration(None)['show_additional_items'], 0)

	def _query(self, filters, type_exists=True, group='Finished Goods'):
		from jagadamba.jagadamba import type_settings
		api = type_settings.frappe
		api._dict = getattr(api, '_dict', None) or Doc
		with patch.object(api.db, 'exists', return_value=type_exists, create=True), \
			patch.object(type_settings, 'get_configuration', return_value={'finished_item_group': group}), \
			patch.object(api, 'get_list', return_value=[['JGES-1', 'Tanker']], create=True) as get_list:
			result = type_settings.finished_item_query('Item', 'tank', 'name', 0, 10, filters)
		return result, get_list.call_args

	def test_finished_item_query_limits_to_type_group_and_company(self):
		result, call = self._query({'type': 'Oil & Gas', 'company': 'Jagadamba'})
		self.assertEqual(result, [['JGES-1', 'Tanker']])
		self.assertEqual(call.kwargs['filters'], {'disabled': 0, 'custom_types': 'Oil & Gas', 'custom_company': 'Jagadamba',
			'item_group': ['descendants of (inclusive)', 'Finished Goods']})
		self.assertEqual(call.kwargs['or_filters'], {'name': ['like', '%tank%'], 'item_name': ['like', '%tank%']})
		self.assertEqual(call.kwargs['limit_page_length'], 10)

	def test_finished_item_query_without_type_uses_default_group_only(self):
		_, call = self._query({'type': '', 'parent_item': 1}, group='Assemblies')
		self.assertEqual(call.kwargs['filters'], {'disabled': 0, 'custom_parent_item': 1,
			'item_group': ['descendants of (inclusive)', 'Assemblies']})

	def test_finished_item_query_ignores_unknown_type(self):
		_, call = self._query({'type': 'Missing'}, type_exists=False, group='')
		self.assertEqual(call.kwargs['filters'], {'disabled': 0})


class ItemCodeTests(unittest.TestCase):
	def setUp(self):
		from jagadamba.jagadamba import item_code
		self.module = item_code
		self.api = item_code.frappe
		self.prefixes = {"Pipes": "404060", "Tools": "502070", "Other": ""}
		self.series = {}
		self.existing = set()
		def getseries(key, digits):
			self.series[key] = self.series.get(key, 0) + 1
			return str(self.series[key]).zfill(digits)
		def sql(query, values=()):
			key = values[-1] if "UPDATE" in query else values[0]
			if query.startswith("SELECT `current`"):
				return [(self.series[key],)] if key in self.series else ()
			if query.startswith("INSERT"):
				self.series[values[0]] = values[1]
			elif query.startswith("UPDATE"):
				self.series[values[1]] = values[0]
			elif "MAX(CAST" in query:
				return [(None,)]
			return ()
		patches = [
			patch.object(item_code, "getseries", side_effect=getseries),
			patch.object(self.api.db, "sql", side_effect=sql),
			patch.object(self.api.db, "get_value", side_effect=lambda dt, name, field=None: self.prefixes.get(name)),
			patch.object(self.api.db, "exists", side_effect=lambda dt, name: name in self.existing),
			patch.object(self.api, "get_cached_value", create=True,
				side_effect=lambda dt, name, field: int(dt == "Type" and name == "Trailers" and field == "auto_item_code")),
		]
		for p in patches:
			p.start()
			self.addCleanup(p.stop)

	def insert(self, **values):
		values.setdefault("custom_types", "Trailers")
		doc = Doc(values)
		self.module.set_item_code(doc)
		return doc.item_code

	def test_new_item_gets_prefix_and_running_number(self):
		self.assertEqual(self.insert(item_group="Pipes"), "4040600001")
		self.assertEqual(self.insert(item_group="Pipes", item_code="anything typed"), "4040600002")
		self.assertEqual(self.insert(item_group="Tools"), "5020700001")

	def test_imported_code_is_kept_without_star_and_counter_moves_past_it(self):
		self.assertEqual(self.insert(item_group="Pipes", item_code="4040600068*"), "4040600068")
		self.assertEqual(self.insert(item_group="Pipes"), "4040600069")
		self.assertEqual(self.insert(item_group="Pipes", item_code="4040600010"), "4040600010")
		self.assertEqual(self.insert(item_group="Pipes"), "4040600070", "lower imports do not move the counter back")

	def test_code_of_another_group_is_not_kept(self):
		self.assertEqual(self.insert(item_group="Pipes", item_code="5020700005"), "4040600001")

	def test_taken_numbers_are_skipped(self):
		self.existing = {"4040600001", "4040600002"}
		self.assertEqual(self.insert(item_group="Pipes"), "4040600003")

	def test_only_auto_item_code_types_are_coded(self):
		self.assertEqual(self.insert(item_group="Pipes", custom_types="Oil & Gas", item_code="OG-1"), "OG-1")
		self.assertEqual(self.insert(item_group="Pipes", custom_types=None, item_code="X-1"), "X-1")
		self.assertIsNone(self.module.get_item_code_preview("Pipes", "Oil & Gas"))
		self.assertEqual(self.series, {})

	def test_category_and_group_prefixes_do_not_code_items(self):
		self.prefixes.update({"Raw Material": "40", "Bars": "4040"})
		self.assertEqual(self.insert(item_group="Bars", item_code="MANUAL-2"), "MANUAL-2")
		self.assertEqual(self.insert(item_group="Raw Material", item_code="MANUAL-3"), "MANUAL-3")
		self.assertIsNone(self.module.get_item_code_preview("Bars", "Trailers"))
		self.assertEqual(self.series, {})

	def test_groups_without_prefix_keep_manual_codes(self):
		self.assertEqual(self.insert(item_group="Other", item_code="MANUAL-1"), "MANUAL-1")

	def test_running_number_limit(self):
		self.series["jagadamba-item-404060"] = 9999
		with self.assertRaises(ValueError):
			self.insert(item_group="Pipes")

	def test_preview_does_not_take_a_number(self):
		self.series["jagadamba-item-404060"] = 68
		self.assertEqual(self.module.get_item_code_preview("Pipes", "Trailers"), {"prefix": "404060", "next": "4040600069"})
		self.assertEqual(self.series["jagadamba-item-404060"], 68)
		self.assertIsNone(self.module.get_item_code_preview("Other", "Trailers"))

	def test_item_group_prefix_rules(self):
		def get_value(dt, name, field=None):
			if isinstance(name, dict):
				return "Existing Group" if name[self.module.PREFIX_FIELD] == "404050" else None
			return {"Bars": "4040"}.get(name)
		with patch.object(self.api.db, "get_value", side_effect=get_value):
			self.module.validate_item_group(Doc(name="Pipes", parent_item_group="Bars", custom_item_code_prefix=" 404060 "))
			for prefix in ("40A", "4", "123456789", "404050", "501010"):
				with self.subTest(prefix=prefix), self.assertRaises(ValueError):
					self.module.validate_item_group(Doc(name="Pipes", parent_item_group="Bars", custom_item_code_prefix=prefix))

	def test_trailers_item_gets_category_and_group_from_sub_group(self):
		parents = {"MS Sheet & Plate": "HR/CR SHEET & PLATE", "HR/CR SHEET & PLATE": "(RM) Raw Material"}
		prefixes = {"MS Sheet & Plate": "401010"}
		def get_value(dt, name, field=None):
			return prefixes.get(name) if field == self.module.PREFIX_FIELD else parents.get(name)
		with patch.object(self.api.db, "get_value", side_effect=get_value):
			doc = Doc(custom_types="Trailers", item_group="MS Sheet & Plate", custom_mat_group="Wrong", custom_material_category="Wrong")
			self.module.set_classification(doc)
			self.assertEqual((doc.custom_material_category, doc.custom_mat_group), ("(RM) Raw Material", "HR/CR SHEET & PLATE"))
			doc = Doc(custom_types="Trailers", item_group="Finished Goods", custom_mat_group="X")
			self.module.set_classification(doc)
			self.assertIsNone(doc.custom_mat_group)
			doc = Doc(custom_types="Oil & Gas", item_group="MS Sheet & Plate", custom_mat_group="Kept")
			self.module.set_classification(doc)
			self.assertEqual(doc.custom_mat_group, "Kept")

	def test_sales_team_item_keeps_its_typed_code_and_no_classification(self):
		self.assertEqual(self.insert(item_group="Pipes", item_code="TT-3AXLE", custom_sales_item=1), "TT-3AXLE")
		self.assertEqual(self.insert(item_group="Pipes"), "4040600001", "the running number was not used up")
		doc = Doc(custom_types="Trailers", custom_sales_item=1, item_group="Pipes",
			custom_mat_group="HR/CR SHEET & PLATE", custom_material_category="(RM) Raw Material")
		self.module.set_classification(doc)
		self.assertEqual((doc.custom_mat_group, doc.custom_material_category), (None, None))

	def test_design_item_cannot_point_to_itself(self):
		with self.assertRaises(ValueError):
			self.module.set_classification(Doc(name="4010100001", custom_design_item="4010100001"))
		self.module.set_classification(Doc(name="4010100001", custom_design_item="JGES-40101001", custom_types=None))

	def test_finished_item_cannot_point_to_itself(self):
		with self.assertRaises(ValueError):
			self.module.set_classification(Doc(name="4010100001", custom_finished_item="4010100001"))

	def test_item_group_tree_titles_carry_the_prefix(self):
		treeview = types.ModuleType("frappe.desk.treeview")
		treeview.get_children = Mock(return_value=[Doc(value="MS Sheet & Plate", title="MS Sheet & Plate", expandable=0),
			Doc(value="Finished Goods", title="Finished Goods", expandable=1)])
		with patch.dict(sys.modules, {"frappe.desk": types.ModuleType("frappe.desk"), "frappe.desk.treeview": treeview}), \
			patch.object(self.api, "get_all", create=True, return_value=[["MS Sheet & Plate", "401010"]]):
			nodes = self.module.get_item_group_tree_nodes("Item Group", "HR/CR SHEET & PLATE", is_root=0)
		self.assertEqual([n["title"] for n in nodes], ["401010 - MS Sheet & Plate", "Finished Goods"])
		self.assertEqual([n["value"] for n in nodes], ["MS Sheet & Plate", "Finished Goods"])
		treeview.get_children.assert_called_once_with("Item Group", "HR/CR SHEET & PLATE", is_root=0)

	def test_item_group_tree_root_call_without_parent(self):
		treeview = types.ModuleType("frappe.desk.treeview")
		treeview.get_children = Mock(return_value=[])
		with patch.dict(sys.modules, {"frappe.desk": types.ModuleType("frappe.desk"), "frappe.desk.treeview": treeview}):
			self.module.get_item_group_tree_nodes("Item Group", is_root=1)
			self.module.get_item_group_tree_nodes("Item Group", None, is_root=1)
		for call in treeview.get_children.call_args_list:
			self.assertEqual(call.args[1], "", "frappe's get_children rejects parent=None")

	def test_classification_query_walks_the_tree(self):
		subs = [Doc(name="MS Sheet & Plate", parent_item_group="HR/CR SHEET & PLATE"),
			Doc(name="TOOLS", parent_item_group="TOOLS, MACHINING"), Doc(name="NUT", parent_item_group="FASTENERS")]
		ups = [("HR/CR SHEET & PLATE", "(RM) Raw Material"), ("TOOLS, MACHINING", "(BO) Bought-out"), ("FASTENERS", "(BO) Bought-out")]
		self.api._dict = getattr(self.api, "_dict", None) or Doc
		with patch.object(self.api, "get_all", create=True, side_effect=lambda dt, filters, fields, as_list=False: ups if as_list else subs):
			def q(level, parent=None, txt=""):
				return self.module.classification_query("Item Group", txt, "name", 0, 20, {"level": level, "parent": parent})
			self.assertEqual(q("category"), [["(BO) Bought-out"], ["(RM) Raw Material"]])
			self.assertEqual(q("group", "(BO) Bought-out"), [["FASTENERS"], ["TOOLS, MACHINING"]])
			self.assertEqual(q("sub_group", "FASTENERS"), [["NUT"]])
			self.assertEqual(q("sub_group", txt="ms sheet"), [["MS Sheet & Plate"]])

	def test_classification_data_matches_the_store_sheet(self):
		import json
		from pathlib import Path
		entries = json.loads(Path("jagadamba/jagadamba/data/item_classification.json").read_text())
		prefixes = [entry["prefix"] for entry in entries]
		self.assertEqual(len(prefixes), len(set(prefixes)))
		self.assertEqual([len(p) for p in prefixes].count(2), 6)
		self.assertEqual([len(p) for p in prefixes].count(6), 127)
		for entry in entries:
			if entry["parent"]:
				self.assertTrue(entry["prefix"].startswith(entry["parent"]))
				self.assertIn(entry["parent"], prefixes)
		self.assertIn({"prefix": "404060", "description": "(A.P.I.) SCHEDULE TUBE/PIPE", "parent": "4040"}, entries)
		self.assertIn({"prefix": "105010", "description": "(FG-TR-FB) FLAT BED TRAILER", "parent": "1050"}, entries)


class BomCuttingTests(unittest.TestCase):
	"""Figures from the client's OCS-2026-027D car carrier cutting list."""
	def setUp(self):
		from jagadamba.jagadamba import bom_cutting
		self.module = bom_cutting
		self.items = {"UB406": Doc(name="UB406", custom_unit_weight=67, custom_size_t=0),
			"PLATE12": Doc(name="PLATE12", custom_unit_weight=0, custom_size_t=12),
			"AXLE": Doc(name="AXLE", custom_unit_weight=0, custom_size_t=0)}

	def test_section_weight_is_length_times_kg_per_metre(self):
		self.assertAlmostEqual(self.module.unit_weight(11971, 0, 0, 67), 802.057)

	def test_plate_weight_uses_item_thickness_when_line_has_none(self):
		weight, qty = self.module.line_quantity(self.items["PLATE12"], "Kg", 1500, 1109, 0, 1, 0)
		self.assertAlmostEqual(weight, 156.7017, places=3)
		self.assertAlmostEqual(qty, 156.7017, places=3)

	def test_count_uom_quantity_is_pieces(self):
		self.assertEqual(self.module.line_quantity(self.items["AXLE"], "Nos", 0, 0, 0, 9, 0), (0, 9))

	def test_typed_weight_without_dimensions_and_tonne(self):
		weight, qty = self.module.line_quantity(self.items["AXLE"], "Tonne", 0, 0, 0, 4, 2.5)
		self.assertEqual(weight, 2.5)
		self.assertAlmostEqual(qty, 0.01)

	def test_weight_uom_without_any_weight_keeps_typed_qty(self):
		self.assertEqual(self.module.line_quantity(self.items["AXLE"], "Kg", 0, 0, 0, 4, 0), (0, None))
		self.assertIsNone(self.module.line_quantity(self.items["UB406"], "Kg", 2000, 0, 0, 0, 0))

	def test_bom_save_sets_lines_and_total_weight(self):
		rows = [Doc(item_code="UB406", uom="Kg", custom_pieces=2, custom_length=11971, qty=1),
			Doc(item_code="PLATE12", uom="Kg", custom_pieces=1, custom_length=1500, custom_width=1109, qty=1),
			Doc(item_code="AXLE", uom="Set", custom_pieces=1, qty=5),
			Doc(item_code="AXLE", uom="Kg", qty=3)]
		doc = Doc(items=rows, custom_types="Trailers")
		with patch.object(self.module.frappe, "get_all", create=True, return_value=list(self.items.values())), \
			patch.object(self.module.frappe, "get_cached_value", create=True, side_effect=lambda dt, name, field: int(name == "Trailers")):
			self.module.apply_cutting_list(doc)
		self.assertEqual(doc.custom_cutting_list, 1)
		self.assertEqual([r.qty for r in rows], [1604.11, 156.7, 1, 3])
		self.assertEqual(rows[0].custom_unit_weight, 802.057)
		self.assertEqual(doc.custom_total_weight, 1763.81)


class BomCuttingScopeTests(unittest.TestCase):
	def test_other_types_keep_their_quantities(self):
		from jagadamba.jagadamba import bom_cutting
		rows = [Doc(item_code="UB406", uom="Kg", custom_pieces=2, custom_length=11971, qty=7)]
		doc = Doc(items=rows, custom_types="Oil & Gas", custom_cutting_list=1)
		with patch.object(bom_cutting.frappe, "get_cached_value", create=True, return_value=0), \
			patch.object(bom_cutting.frappe, "get_all", create=True) as get_all:
			bom_cutting.apply_cutting_list(doc)
		self.assertEqual((rows[0].qty, doc.custom_cutting_list), (7, 0))
		get_all.assert_not_called()

	def test_bom_has_no_vehicle_type_and_cutting_section_follows_flag(self):
		import json
		from pathlib import Path
		bom = {f['fieldname']: f for f in json.loads(Path('jagadamba/jagadamba/custom/bom.json').read_text())['custom_fields']}
		self.assertNotIn('custom_vehicle_type', bom)
		self.assertEqual(bom['custom_cutting_list']['fetch_from'], 'custom_types.bom_cutting_list')
		self.assertEqual(bom['oil_gas_item']['insert_after'], 'custom_cutting_list')
		lines = {f['fieldname']: f for f in json.loads(Path('jagadamba/jagadamba/custom/bom_item.json').read_text())['custom_fields']}
		self.assertEqual(lines['custom_cutting_section']['depends_on'], 'eval:parent.custom_cutting_list')

	def test_setup_ticks_trailers_and_removes_vehicle_type_once(self):
		from jagadamba.patches import setup_estimation
		api = setup_estimation.frappe
		with patch.object(api.db, "exists", side_effect=lambda dt, name: dt in ("Type", "Custom Field")), patch.object(api.db, "set_value") as write, \
			patch.object(api.db, "sql") as sql, patch.object(api, "delete_doc", create=True) as delete, \
			patch.object(api, "clear_cache", create=True), patch.object(api, "clear_document_cache", create=True), \
			patch.object(api, "get_doc", return_value=Mock()) as log:
			setup_estimation._setup_bom_cutting_list()
		write.assert_called_once_with("Type", "Trailers", "bom_cutting_list", 1, update_modified=False)
		self.assertIn("custom_cutting_list", sql.call_args.args[0])
		delete.assert_called_once_with("Custom Field", "BOM-custom_vehicle_type", ignore_permissions=True, force=True)
		log.assert_called_once_with({"doctype": "Patch Log", "patch": setup_estimation.BOM_CUTTING_LIST_MARKER})


class DashboardQueryTests(unittest.TestCase):
	def test_project_pipeline_uses_a_fixed_number_of_queries(self):
		from jagadamba.jagadamba import api
		projects = [Doc(name=f"P{i}", project_name=f"Project {i}", customer="C", status="Open") for i in range(3)]
		tables = {
			"Sales Order": [Doc(project="P0", name="SO-1", custom_quotation="Q-1", custom_types="Trailers"),
				Doc(project="P0", name="SO-0", custom_quotation=None, custom_types="Trailers"),
				Doc(project="P1", name="SO-2", custom_quotation=None, custom_types="Oil & Gas")],
			"Order Confirmation Sheet": [Doc(project="P0", name="OCS-1")],
			"BOM": [Doc(project="P0", name="BOM-1", docstatus=1)],
			"Work Order": [Doc(project="P0", name="WO-1", status="In Process", produced_qty=1, qty=4)],
		}
		def get_all(doctype, filters=None, fields=None, order_by=None, as_list=False, **kw):
			if doctype == "Quotation":
				return [("Q-1", "FLATBED-40")]
			return tables[doctype]
		with patch.object(api.frappe.db, "get_all", create=True, return_value=projects), \
			patch.object(api.frappe.db, "table_exists", create=True, return_value=True), \
			patch.object(api.frappe, "get_all", create=True, side_effect=get_all) as calls:
			rows = api.get_project_pipeline()
			trailers = api.get_project_pipeline(type="Trailers")
		self.assertEqual(calls.call_count, 10, "five lookups per call, not per project")
		self.assertEqual([r["stage"] for r in rows], ["Production", "Sales Order", "Lead / Quotation"])
		self.assertEqual((rows[0]["sales_order"], rows[0]["vehicle_type"], rows[0]["bom_status"], rows[0]["wo_percent"]),
			("SO-1", "FLATBED-40", "Submitted", 25.0))
		self.assertEqual([r["project"] for r in trailers], ["P0"])

	def test_bank_balances_in_one_query(self):
		from jagadamba.jagadamba import accounting_dashboard as dash
		accounts = [Doc(name="Bank A", account_name="Bank A", account_type="Bank"),
			Doc(name="Cash", account_name="Cash", account_type="Cash")]
		with patch.object(dash.frappe.db, "get_all", create=True, return_value=accounts), \
			patch.object(dash.frappe.db, "sql", return_value=[("Cash", 900)]) as sql:
			rows = dash.get_bank_cash_accounts("Jagadamba")
		sql.assert_called_once()
		self.assertEqual([(r["account"], r["balance"]) for r in rows], [("Cash", 900), ("Bank A", 0)])


class ProjectTypeTests(unittest.TestCase):
	def test_empty_type_fields_come_from_sales_order(self):
		from jagadamba.jagadamba import utils
		doc = Doc(sales_order="SO-1", custom_types="Trailers")
		source = Doc(custom_types="Oil & Gas", custom_vehicle_type="FLATBED", oil_gas_item=None)
		with patch.object(utils.frappe.db, "get_value", return_value=source):
			utils.fill_type_from_sales_order(doc)
		self.assertEqual((doc.custom_types, doc.custom_vehicle_type, doc.oil_gas_item), ("Trailers", "FLATBED", None))

	def test_complete_project_does_not_query(self):
		from jagadamba.jagadamba import utils
		doc = Doc(sales_order="SO-1", custom_types="T", custom_vehicle_type="V", oil_gas_item="J")
		with patch.object(utils.frappe.db, "get_value") as lookup:
			utils.fill_type_from_sales_order(doc)
		lookup.assert_not_called()


class Bom(Doc):
	items = property(lambda self: self["items"])


class MaterialRequestFromBomTests(unittest.TestCase):
	def run_request(self, bom):
		from jagadamba.jagadamba import api
		mr = Doc(items=[])
		mr.append = lambda table, row: mr[table].append(row)
		bom.check_permission = Mock()
		with patch.object(api.frappe, "get_doc", return_value=bom), \
			patch.object(api.frappe, "new_doc", create=True, return_value=mr):
			api.create_material_request_from_bom("BOM-0001")
		return mr["items"]

	def test_users_without_material_request_access_are_refused(self):
		from jagadamba.jagadamba import api
		def no_access(doctype, ptype=None, throw=False, **kw):
			raise api.frappe.PermissionError(f"No {ptype} permission on {doctype}")
		with patch.object(api.frappe, "has_permission", side_effect=no_access), \
			patch.object(api.frappe, "new_doc", create=True) as new_doc:
			with self.assertRaises(PermissionError):
				api.create_material_request_from_bom("BOM-0001")
		new_doc.assert_not_called()

	def test_requests_exploded_raw_materials_once_per_item(self):
		bom = Bom(company="Jagadamba", project=None, items=[Doc(item_code="SFG-CHASSIS")], exploded_items=[
			Doc(item_code="UB406", item_name="UB 406", description="", stock_qty=1604.11, stock_uom="Kg"),
			Doc(item_code="UB406", item_name="UB 406", description="", stock_qty=315.57, stock_uom="Kg"),
			Doc(item_code="AXLE", item_name="Axle", description="", stock_qty=1, stock_uom="Set")])
		lines = self.run_request(bom)
		self.assertEqual([(l["item_code"], round(l["qty"], 2), l["uom"]) for l in lines], [("UB406", 1919.68, "Kg"), ("AXLE", 1, "Set")])

	def test_without_exploded_items_lines_are_summed_per_item_and_uom(self):
		bom = Bom(company="Jagadamba", project=None, exploded_items=[], items=[
			Doc(item_code="IPE100", item_name="IPE", description="", qty=223.16, uom="Kg", stock_uom="Kg"),
			Doc(item_code="IPE100", item_name="IPE", description="", qty=15.39, uom="Kg", stock_uom="Kg")])
		self.assertEqual([(l["item_code"], round(l["qty"], 2)) for l in self.run_request(bom)], [("IPE100", 238.55)])


if __name__ == "__main__":
	unittest.main()


class CrmDashboardTests(unittest.TestCase):
	def test_rates_round_and_survive_no_leads(self):
		from jagadamba.jagadamba import crm_dashboard as crm
		self.assertEqual(crm.rate(1, 3), 33.3)
		self.assertEqual(crm.rate(5, 0), 0)

	def test_dashboard_goes_first_once(self):
		from jagadamba.jagadamba import crm_dashboard as crm
		content = [{"id": "a", "type": "chart", "data": {"chart_name": "Territory Wise Sales", "col": 12}}]
		updated = crm.with_dashboard(content)
		self.assertEqual(updated[0]["data"]["custom_block_name"], "CRM Dashboard")
		self.assertEqual(updated[2:], content)
		self.assertIsNone(crm.with_dashboard(updated))

	def test_workspace_gets_block_and_child_row_without_saving_the_doc(self):
		from jagadamba.jagadamba import crm_dashboard as crm
		api = crm.frappe
		def exists(doctype, name=None):
			return doctype != "Workspace Custom Block"
		with patch.object(api.db, "exists", side_effect=exists), \
			patch.object(api.db, "get_value", return_value='[{"id": "a", "type": "spacer", "data": {}}]'), \
			patch.object(api.db, "set_value") as write, \
			patch.object(api.db, "count", return_value=0), \
			patch.object(api, "clear_cache", create=True), \
			patch.object(api, "get_doc") as child:
			crm.add_to_workspace()
		self.assertEqual(write.call_args.args[:3][:2], ("Workspace", "CRM"))
		self.assertIn("CRM Dashboard", write.call_args.args[3])
		self.assertFalse(write.call_args.kwargs["update_modified"])
		row = child.call_args.args[0]
		self.assertEqual((row["parent"], row["parentfield"], row["custom_block_name"]), ("CRM", "custom_blocks", "CRM Dashboard"))
		child.return_value.db_insert.assert_called_once()

	def test_workspace_left_alone_when_block_present(self):
		from jagadamba.jagadamba import crm_dashboard as crm
		api = crm.frappe
		present = '[{"type": "custom_block", "data": {"custom_block_name": "CRM Dashboard"}}]'
		with patch.object(api.db, "exists", return_value=True), \
			patch.object(api.db, "get_value", return_value=present), \
			patch.object(api.db, "set_value") as write, \
			patch.object(api, "clear_cache", create=True), \
			patch.object(api, "get_doc") as child:
			crm.add_to_workspace()
		write.assert_not_called()
		child.assert_not_called()

	def test_fixture_block_is_exported_and_animated(self):
		import json
		import pathlib
		base = pathlib.Path(__file__).resolve().parents[1] / "jagadamba"
		blocks = {b["name"]: b for b in json.loads((base / "fixtures" / "custom_html_block.json").read_text())}
		block = blocks["CRM Dashboard"]
		self.assertIn("jagadamba.dashboard.enhance(root)", block["script"])
		self.assertIn("crm_dashboard.get_crm_dashboard_data", block["script"])
		self.assertIn('id="crCrmDashboard"', block["html"])
		self.assertIn('"CRM Dashboard"', (base / "hooks.py").read_text())


class BomCreatorCopyTests(unittest.TestCase):
	def setUp(self):
		from jagadamba.jagadamba import bom_creator
		self.module = bom_creator

	def boms(self):
		def line(idx, item, qty, bom_no=None, **kw):
			return Doc(idx=idx, item_code=item, qty=qty, uom="Nos", stock_uom="Nos", conversion_factor=1, bom_no=bom_no, **kw)
		return {
			"BOM-TRAILER": Doc(name="BOM-TRAILER", quantity=1, items=[line(1, "CHASSIS", 1, "BOM-CHASSIS"), line(2, "TYRE", 12)]),
			# Chassis BOM is made for 2 chassis: its lines halve for the 1 the trailer needs.
			"BOM-CHASSIS": Doc(name="BOM-CHASSIS", quantity=2, items=[line(1, "BEAM", 4, "BOM-BEAM"), line(2, "PLATE", 10),
				line(3, "BRACKET", 6, "BOM-BRACKET", do_not_explode=1)]),
			"BOM-BEAM": Doc(name="BOM-BEAM", quantity=1, items=[line(1, "UB 406", 12.5), line(2, "CHASSIS", 1, "BOM-CHASSIS")]),
			"BOM-BRACKET": Doc(name="BOM-BRACKET", quantity=1, items=[line(1, "ANGLE", 3)]),
		}

	def test_bom_becomes_a_tree_with_scaled_quantities(self):
		boms = self.boms()
		rows = self.module.rows_from_bom(boms["BOM-TRAILER"], "NEW-TRAILER", boms.get)
		self.assertEqual([(r["item_code"], r["fg_item"], r["parent_row_no"], r["qty"]) for r in rows], [
			("CHASSIS", "NEW-TRAILER", "", 1),
			("BEAM", "CHASSIS", "1", 2),
			("UB 406", "BEAM", "2", 25),
			("CHASSIS", "BEAM", "2", 2),  # BOM-CHASSIS is already on the path: not opened again
			("PLATE", "CHASSIS", "1", 5),
			("BRACKET", "CHASSIS", "1", 3),  # Do Not Explode: stays a plain material
			("TYRE", "NEW-TRAILER", "", 12),
		])
		self.assertTrue(all(r["do_not_explode"] == 1 for r in rows))

	def test_bom_copy_scales_with_the_new_quantity(self):
		boms = self.boms()
		rows = self.module.rows_from_bom(boms["BOM-TRAILER"], "NEW-TRAILER", boms.get, factor=3)
		self.assertEqual([r["qty"] for r in rows][:3], [3, 6, 75])
		self.assertEqual(rows[-1]["stock_qty"], 36)

	def test_bom_creator_copy_keeps_order_and_points_top_rows_at_the_new_product(self):
		source = Doc(item_code="OLD-TRAILER", items=[
			Doc(idx=2, item_code="BEAM", fg_item="OLD-TRAILER", parent_row_no="", qty=2, conversion_factor=1),
			Doc(idx=3, item_code="UB 406", fg_item="BEAM", parent_row_no="2", qty=25, conversion_factor=1, instruction="Cut 6 m"),
			Doc(idx=1, item_code="TYRE", fg_item="OLD-TRAILER", parent_row_no="", qty=12, conversion_factor=1),
		])
		rows = self.module.rows_from_bom_creator(source, "NEW-TRAILER", factor=0.5)
		self.assertEqual([(r["item_code"], r["fg_item"], r["parent_row_no"], r["qty"]) for r in rows], [
			("TYRE", "NEW-TRAILER", "", 6), ("BEAM", "NEW-TRAILER", "", 1), ("UB 406", "BEAM", "2", 12.5)])
		self.assertEqual(rows[2]["instruction"], "Cut 6 m")

	def test_bom_creator_copy_follows_the_parent_item_not_a_wrong_row_number(self):
		# Seen on 0CS-STD-027: row 3 belongs to 2050100001 (row 1) but its Parent Row No says 2.
		source = Doc(item_code="1050100006", items=[
			Doc(idx=1, item_code="2050100001", fg_item="1050100006", parent_row_no=None, qty=1),
			Doc(idx=2, item_code="3050100005", fg_item="1050100006", parent_row_no=None, qty=1),
			Doc(idx=3, item_code="8010100002", fg_item="2050100001", parent_row_no="2", qty=1),
			Doc(idx=4, item_code="8010100001", fg_item="2050100001", parent_row_no="1", qty=1),
			Doc(idx=5, item_code="5010500025", fg_item="3050100005", parent_row_no="2", qty=1),
			Doc(idx=6, item_code="4010100004", fg_item="LOST-PARENT", parent_row_no="9", qty=2),
		])
		rows = self.module.rows_from_bom_creator(source, "NEW-TRAILER")
		self.assertEqual([(r["fg_item"], r["parent_row_no"]) for r in rows], [
			("NEW-TRAILER", ""), ("NEW-TRAILER", ""), ("2050100001", "1"), ("2050100001", "1"), ("3050100005", "2"),
			("NEW-TRAILER", "")])

	def test_create_from_previous_bom(self):
		boms = self.boms()
		api = self.module.frappe
		created = Mock()
		created.name = "TRAILER-V2"
		def get_doc(arg, name=None):
			if isinstance(arg, dict):
				created.data = arg
				return created
			return boms[name]
		boms["BOM-TRAILER"].check_permission = Mock()
		boms["BOM-TRAILER"].docstatus = 1
		boms["BOM-TRAILER"].project = "OLD-PROJECT"
		with patch.object(api, "get_doc", side_effect=get_doc):
			name = self.module.create_from_previous("TRAILER-V2", "Jagadamba", "NEW-TRAILER", 2, "Previous BOM", "BOM-TRAILER",
				project="NEW-PROJECT")
		self.assertEqual(created.data["project"], "NEW-PROJECT", "never the previous BOM's project")
		self.assertEqual(name, "TRAILER-V2")
		created.insert.assert_called_once()
		self.assertEqual((created.data["doctype"], created.data["item_code"], created.data["qty"]), ("BOM Creator", "NEW-TRAILER", 2))
		self.assertEqual(created.data["items"][0]["qty"], 2)

	def test_copy_without_a_project_links_to_none(self):
		boms = self.boms()
		created = Mock()
		boms["BOM-TRAILER"].update(check_permission=Mock(), docstatus=1, project="OLD-PROJECT")
		def get_doc(arg, name=None):
			if isinstance(arg, dict):
				created.data = arg
				return created
			return boms[name]
		with patch.object(self.module.frappe, "get_doc", side_effect=get_doc):
			self.module.create_from_previous("TRAILER-V2", "Jagadamba", "NEW-TRAILER", 1, "Previous BOM", "BOM-TRAILER")
		self.assertIsNone(created.data["project"])

	def test_create_from_previous_needs_a_source(self):
		with self.assertRaises(ValueError):
			self.module.create_from_previous("X", "Jagadamba", "NEW-TRAILER", 1, "", "")


class DesignMaterialRequestTests(unittest.TestCase):
	def test_design_engineer_gets_material_request_rights_once_without_submit(self):
		from jagadamba.patches import setup_estimation
		api = setup_estimation.frappe
		permissions = types.ModuleType("frappe.permissions")
		permissions.add_permission = Mock()
		permissions.update_permission_property = Mock()
		with patch.dict(sys.modules, {"frappe.permissions": permissions}), \
			patch.object(api.db, "exists", side_effect=lambda dt, name: dt == "Role"), \
			patch.object(api, "get_doc") as log:
			setup_estimation._allow_design_material_requests()
		permissions.add_permission.assert_called_once_with("Material Request", "Design Engineer", 0)
		rights = [c.args[3] for c in permissions.update_permission_property.call_args_list]
		self.assertEqual(rights, ["read", "write", "create", "print", "email", "report"])
		self.assertNotIn("submit", rights)
		log.assert_called_once_with({"doctype": "Patch Log", "patch": setup_estimation.DESIGN_MATERIAL_REQUEST_MARKER})

	def test_workflow_lets_design_engineer_edit_and_send_drafts_only(self):
		import json
		import pathlib
		path = pathlib.Path(__file__).resolve().parents[1] / "jagadamba" / "fixtures" / "workflow.json"
		flow = next(w for w in json.loads(path.read_text()) if w["name"] == "Material Request Approval")
		self.assertEqual(flow["states"][0]["allow_edit"], "Project Engineer", "default state row unchanged")
		self.assertEqual(sorted(s["state"] for s in flow["states"] if s["allow_edit"] == "Design Engineer"), ["Draft", "Rejected"])
		self.assertEqual(sorted((t["state"], t["action"]) for t in flow["transitions"] if t["allowed"] == "Design Engineer"),
			[("Draft", "Submit for First Release"), ("Rejected", "Submit for First Release")])


class MultiLevelBomTests(unittest.TestCase):
	def run_button(self, status, docstatus=1):
		from jagadamba.jagadamba import bom_creator
		doc = Mock(docstatus=docstatus, status=status)
		with patch.object(bom_creator.frappe, "get_doc", return_value=doc), \
			patch.object(bom_creator.frappe, "get_all", create=True, return_value=["BOM-45-003"]):
			result = bom_creator.create_multi_level_boms("test8393")
		return doc, result

	def test_completed_creator_lists_its_boms_without_creating_again(self):
		doc, result = self.run_button("Completed")
		doc.check_permission.assert_called_once_with("submit")
		doc.enqueue_create_boms.assert_not_called()
		self.assertEqual(result, {"status": "Completed", "boms": ["BOM-45-003"]})

	def test_running_creation_is_not_started_twice(self):
		doc, _ = self.run_button("In Progress")
		doc.enqueue_create_boms.assert_not_called()

	def test_failed_or_pending_creation_starts_from_the_saved_document(self):
		for status in ("Submitted", "Failed"):
			doc, _ = self.run_button(status)
			doc.enqueue_create_boms.assert_called_once()

	def test_draft_is_refused(self):
		with self.assertRaises(ValueError):
			self.run_button("Draft", docstatus=0)


class SubAssemblyDetailsTests(unittest.TestCase):
	def test_materials_and_documents_of_a_sub_assembly_bom(self):
		from jagadamba.jagadamba import bom_sub_assembly as sub
		api = sub.frappe
		bom = Doc(name="BOM-2050100001-005", item="2050100001", quantity=1, custom_drawing="DRW-2026-0007", items=[
			Doc(item_code="4010100008", description="<div><p>MS Sheet ST-52,\n 3.5mm</p></div>", item_name="MS Sheet", bom_no=None),
			Doc(item_code="4020700017", description="", item_name="European I-Beam IPE550", bom_no="BOM-4020700017-001"),
		])
		bom.check_permission = Mock()
		drawing = Doc(name="DRW-2026-0007", drawing_no="TT-18M-CH-01", revision_no="2", drawing_attachments=[
			Doc(file="/private/files/chassis.pdf", file_name="chassis.pdf", role=None),
			Doc(file="/private/files/costing.xlsx", file_name="costing.xlsx", role="Management"),
		])
		def get_all(doctype, filters=None, fields=None, pluck=None, order_by=None):
			if doctype == "File":
				return [Doc(file_name="cutting-list.xlsx", file_url="/private/files/cutting-list.xlsx")]
			return ["DRW-2026-0007"]  # Documents pointing at the BOM: the same drawing, listed once
		with patch.object(api, "get_doc", side_effect=lambda dt, name: bom if dt == "BOM" else drawing), \
			patch.object(api, "get_all", create=True, side_effect=get_all), \
			patch.object(api, "get_roles", create=True, return_value=["Design Engineer"]), \
			patch.object(api.db, "exists", return_value=True), \
			patch.object(api.db, "table_exists", create=True, return_value=True), \
			patch.object(api, "has_permission", return_value=True):
			data = sub.get_sub_assembly_details("BOM-2050100001-005")
		bom.check_permission.assert_called_once_with("read")
		self.assertEqual([(m["item_code"], m["description"], m["bom_no"]) for m in data["materials"]], [
			("4010100008", "MS Sheet ST-52, 3.5mm", ""), ("4020700017", "European I-Beam IPE550", "BOM-4020700017-001")])
		self.assertEqual([(d["label"], d["url"]) for d in data["documents"]], [
			("cutting-list.xlsx", "/private/files/cutting-list.xlsx"),
			("DRW-2026-0007 TT-18M-CH-01 Rev 2", "/app/documents/DRW-2026-0007"),
			("chassis.pdf", "/private/files/chassis.pdf"),
		], "the Management-only file is left out")


class BomDescriptionTests(unittest.TestCase):
	def test_description_field_sits_under_item_and_is_read_only(self):
		import json
		import pathlib
		path = pathlib.Path(__file__).resolve().parents[1] / "jagadamba" / "jagadamba" / "custom" / "bom.json"
		field = next(c for c in json.loads(path.read_text())["custom_fields"] if c["fieldname"] == "custom_item_description")
		self.assertEqual((field["insert_after"], field["fetch_from"], field["read_only"], field["fieldtype"]),
			("item", "item.description", 1, "Text Editor"))

	def test_existing_boms_filled_once_from_their_description(self):
		from jagadamba.patches import setup_estimation
		api = setup_estimation.frappe
		with patch.object(api.db, "exists", return_value=False), patch.object(api.db, "sql") as sql, \
			patch.object(api, "get_doc") as log:
			setup_estimation._fill_bom_item_description()
		self.assertIn("SET custom_item_description = description", sql.call_args.args[0])
		log.assert_called_once_with({"doctype": "Patch Log", "patch": setup_estimation.BOM_ITEM_DESCRIPTION_MARKER})


class SubAssemblySectionTests(unittest.TestCase):
	def test_sub_assembly_section_is_collapsible(self):
		import json
		import pathlib
		path = pathlib.Path(__file__).resolve().parents[1] / "jagadamba" / "jagadamba" / "custom" / "bom_item.json"
		section = next(c for c in json.loads(path.read_text())["custom_fields"] if c["fieldname"] == "custom_sub_assembly_section")
		self.assertEqual((section["collapsible"], section["depends_on"]), (1, "eval:doc.bom_no"))


class BomFromProjectTests(unittest.TestCase):
	def run_create(self, project, lines, item=None):
		from jagadamba.jagadamba import api
		bom = Doc()
		def get_value(doctype, name, fields=None, as_dict=False):
			if doctype == "Project":
				return Doc(project)
			return (10, 40)  # Finished Goods group lft/rgt
		def get_all(doctype, filters=None, fields=None, order_by=None, pluck=None):
			if doctype == "Sales Order Item":
				return [Doc(item_code=code, item_group=group) for code, group in lines]
			return ["(FG)Finished Goods", "(FG-TR-CC) CAR CARRIER TRAILER"]
		with patch.object(api.frappe.db, "get_value", side_effect=get_value), \
			patch.object(api.frappe.db, "exists", return_value=True), \
			patch.object(api.frappe, "get_all", create=True, side_effect=get_all), \
			patch.object(api.frappe, "new_doc", create=True, return_value=bom), \
			patch("jagadamba.jagadamba.type_settings.get_configuration", return_value={"finished_item_group": "(FG)Finished Goods"}):
			result = api.create_bom_from_project("PROJ-0031", item)
		return result

	PROJECT = types.MappingProxyType(dict(custom_types="Trailers", custom_vehicle_type="", oil_gas_item="",
		sales_order="SAL-ORD-2026-00045"))

	def test_vehicle_type_on_project_wins(self):
		bom = self.run_create(dict(self.PROJECT, custom_vehicle_type="1050100001"), [("1050400001", "(FG-TR-CC) CAR CARRIER TRAILER")])
		self.assertEqual((bom.item, bom.project, bom.custom_types), ("1050100001", "PROJ-0031", "Trailers"))

	def test_finished_good_on_the_sales_order_when_project_has_none(self):
		# Seen on live: SAL-ORD-2026-00045 has 1050400001 only in its items, no Vehicle Type.
		bom = self.run_create(dict(self.PROJECT), [("1050400001", "(FG-TR-CC) CAR CARRIER TRAILER"), ("TYRE", "(RM) Raw Material")])
		self.assertEqual(bom.item, "1050400001")

	def test_several_finished_goods_ask_which(self):
		lines = [("1050400001", "(FG-TR-CC) CAR CARRIER TRAILER"), ("1050400002", "(FG)Finished Goods")]
		self.assertEqual(self.run_create(dict(self.PROJECT), lines), {"choose": ["1050400001", "1050400002"]})
		self.assertEqual(self.run_create(dict(self.PROJECT), lines, item="1050400002").item, "1050400002")
		self.assertEqual(self.run_create(dict(self.PROJECT), lines, item="NOT-ON-ORDER"), {"choose": ["1050400001", "1050400002"]})

	def test_no_finished_good_anywhere_is_refused(self):
		with self.assertRaises(ValueError):
			self.run_create(dict(self.PROJECT), [("TYRE", "(RM) Raw Material")])


class ProductionCompanyTests(unittest.TestCase):
	def summary(self, company):
		from jagadamba.jagadamba import api
		counted = {}
		def count(doctype, filters=None):
			counted.setdefault(doctype, []).append(dict(filters or {}))
			return 0
		with patch.object(api.frappe.db, "count", create=True, side_effect=count), \
			patch.object(api.frappe.db, "get_all", create=True, return_value=["SO-1"]):
			api.get_pipeline_summary(company=company)
		return counted

	def test_every_card_follows_the_company(self):
		counted = self.summary("POOL PROCESS")
		for doctype in ("Lead", "Quotation", "Sales Order", "BOM", "Work Order", "Job Card"):
			for filters in counted[doctype]:
				self.assertEqual(filters.get("company"), "POOL PROCESS", doctype)
		self.assertEqual(counted["Order Confirmation Sheet"][0]["sales_order"], ["in", ["SO-1"]])

	def test_all_companies_has_no_company_filter(self):
		counted = self.summary(None)
		self.assertFalse(any("company" in f for fs in counted.values() for f in fs))


class CustomizationSyncTests(unittest.TestCase):
	def run_sync(self, stored, force=False):
		from jagadamba import customizations
		applied, saved = [], {}
		utils = types.ModuleType("frappe.modules.utils")
		utils.sync_customizations_for_doctype = lambda data, folder, name: applied.append(name)
		folder = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "jagadamba" / "jagadamba" / "custom")
		with patch.dict(sys.modules, {"frappe.modules": types.ModuleType("frappe.modules"), "frappe.modules.utils": utils}), \
			patch.object(customizations, "custom_folder", return_value=folder), \
			patch.object(customizations.frappe.db, "get_global", create=True, side_effect=lambda key: stored.get(key)), \
			patch.object(customizations.frappe.db, "set_global", create=True, side_effect=saved.__setitem__):
			customizations.sync(force=force)
		return applied, saved

	def test_first_migrate_applies_every_file_then_nothing(self):
		applied, saved = self.run_sync({})
		self.assertIn("bom.json", applied)
		self.assertEqual(len(applied), len(saved))
		self.assertEqual(self.run_sync(saved)[0], [], "unchanged files are skipped")

	def test_only_the_changed_file_is_applied(self):
		_, saved = self.run_sync({})
		saved["jagadamba_customization_hash:lead.json"] = "old"
		self.assertEqual(self.run_sync(saved)[0], ["lead.json"])

	def test_force_applies_all(self):
		_, saved = self.run_sync({})
		self.assertEqual(len(self.run_sync(saved, force=True)[0]), len(saved))

	def test_frappe_does_not_also_sync_them(self):
		import glob
		import json
		import pathlib
		root = pathlib.Path(__file__).resolve().parents[1]
		for f in glob.glob(str(root / "jagadamba" / "jagadamba" / "custom" / "*.json")):
			with open(f) as fh:
				self.assertEqual(json.load(fh).get("sync_on_migrate"), 0, f)


class DeskDashboardTests(unittest.TestCase):
	def card(self, **values):
		base = dict(name="Sales Orders to Deliver", document_type="Sales Order", function="Count",
			filters_json='[["Sales Order","status","in",["To Deliver"],false]]',
			dynamic_filters_json='[["Sales Order","company","=","frappe.defaults.get_user_default(\\"Company\\")"]]')
		base.update(values)
		return Doc(base)

	def filters(self, card, has_company=True):
		from jagadamba.jagadamba import desk_dashboard as dd
		meta = Mock()
		meta.has_field = lambda field: has_company
		with patch.object(dd.frappe, "get_meta", create=True, return_value=meta), \
			patch.object(dd.frappe, "parse_json", create=True, side_effect=lambda v: __import__("json").loads(v) if isinstance(v, str) else v), \
			patch.object(dd, "fiscal_year", return_value=["2026-01-01", "2026-12-31"]):
			return dd.card_filters(card, "POOL PROCESS")

	def test_company_from_the_header_replaces_the_users_default(self):
		filters = self.filters(self.card())
		self.assertIn(["Sales Order", "company", "=", "POOL PROCESS", False], filters)
		self.assertFalse(any("get_user_default" in str(f) for f in filters))

	def test_no_company_filter_on_shared_masters(self):
		filters = self.filters(self.card(document_type="Customer", dynamic_filters_json="[]", filters_json="[]"), has_company=False)
		self.assertEqual(filters, [])

	def test_fiscal_year_range_and_this_month_for_stale_monthly_cards(self):
		bills = self.filters(self.card(dynamic_filters_json='[["Sales Invoice","posting_date","Between","(frappe.boot.current_fiscal_year)"]]'))
		self.assertIn(["Sales Invoice", "posting_date", "between", ["2026-01-01", "2026-12-31"], False], bills)
		monthly = self.filters(self.card(name="Monthly Total Work Order", document_type="Work Order", dynamic_filters_json="[]",
			filters_json='[["Work Order","docstatus","=",1],["Work Order","creation","between",["2020-06-08","2020-07-08"]]]'))
		self.assertIn(["Work Order", "creation", "Timespan", "this month", False], monthly)
		self.assertFalse(any(f[2] == "between" for f in monthly))

	def test_tiles_open_their_list_filtered(self):
		from jagadamba.jagadamba import desk_dashboard as dd
		self.assertEqual(dd.route_options([["SO", "company", "=", "J", False], ["SO", "status", "in", ["A"], False]]), {"company": "J"})

	def test_cards_without_a_type_count_as_document_type_cards(self):
		from jagadamba.jagadamba import desk_dashboard as dd
		card = self.card(type=None, label="", function="Count")
		card.as_dict = lambda: dict(card)
		result = types.ModuleType("frappe.desk.doctype.number_card.number_card")
		result.get_result = lambda doc, filters: 4
		mods = {n: types.ModuleType(n) for n in ("frappe.desk", "frappe.desk.doctype", "frappe.desk.doctype.number_card")}
		mods["frappe.desk.doctype.number_card.number_card"] = result
		with patch.dict(sys.modules, mods), \
			patch.object(dd.frappe, "get_cached_doc", create=True, return_value=card), \
			patch.object(dd.frappe, "has_permission", return_value=True), \
			patch.object(dd, "card_filters", return_value=[]):
			out = dd.number_card("Ongoing Job Card", "J", "AED")
		self.assertEqual((out["value"], out["label"], out["currency"]), (4, "Ongoing Job Card", None))

	def test_cards_come_from_the_desk_tables_not_its_layout(self):
		from jagadamba.jagadamba import desk_dashboard as dd
		desk = Doc(content='[{"type": "custom_block", "data": {"custom_block_name": "Desk Dashboard"}}]', roles=[],
			number_cards=[Doc(number_card_name="Total Leads")], charts=[Doc(chart_name="Sales Orders by Status")])
		with patch.object(dd.frappe, "get_cached_doc", create=True, return_value=desk), \
			patch.object(dd.frappe, "get_cached_value", create=True, return_value="AED"), \
			patch.object(dd, "number_card", side_effect=lambda name, *a: {"name": name}), \
			patch.object(dd, "dashboard_chart", side_effect=lambda name, *a: {"name": name}):
			out = dd.get_desk_dashboard("Sales Desk", "Jagadamba")
		self.assertEqual([c["name"] for c in out["cards"]], ["Total Leads"])
		self.assertEqual([c["name"] for c in out["charts"]], ["Sales Orders by Status"])
