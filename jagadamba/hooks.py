app_name = "jagadamba"
app_title = "Jagadamba"
app_publisher = "Emeron Infospace"
app_description = "Jagadamba"
app_email = "info@emeron.io"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "jagadamba",
# 		"logo": "/assets/jagadamba/logo.png",
# 		"title": "Jagadamba",
# 		"route": "/jagadamba",
# 		"has_permission": "jagadamba.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/jagadamba/css/jagadamba.css"
app_include_js = "jagadamba.bundle.js"

# include js, css files in header of web template
# web_include_css = "/assets/jagadamba/css/jagadamba.css"
# web_include_js = "/assets/jagadamba/js/jagadamba.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "jagadamba/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doc_events = {
    "Purchase Order": {
        "validate": [
            "jagadamba.jagadamba.purchase_order_validations.validate_po",
            "jagadamba.jagadamba.utils.set_cost_center_from_type",
        ],
        "before_submit": "jagadamba.jagadamba.purchase_order_validations.before_submit_po",
    },
    "BOM": {
        "before_validate": "jagadamba.jagadamba.bom_cutting.apply_cutting_list",
    },
    "Work Order": {
        "validate": "jagadamba.jagadamba.work_order_validations.validate_wo",
        "before_submit": "jagadamba.jagadamba.work_order_validations.before_submit_wo",
    },
    "Customer": {
        "before_insert": "jagadamba.jagadamba.overrides.customer_overrides.before_insert",
    },
    "Item": {
        "before_insert": "jagadamba.jagadamba.item_code.set_item_code",
        "validate": "jagadamba.jagadamba.item_code.set_classification",
    },
    "Item Group": {
        "validate": "jagadamba.jagadamba.item_code.validate_item_group",
        "on_update": "jagadamba.jagadamba.item_code.sync_item_group_counter",
    },
    "Lead": {
        "validate": "jagadamba.jagadamba.type_settings.sync_type_settings",
    },
    "Opportunity": {
        "validate": "jagadamba.jagadamba.type_settings.sync_type_settings",
        "before_insert": "jagadamba.jagadamba.overrides.opportunity_overrides.before_insert",
    },
    "Quotation": {
        "before_insert": "jagadamba.jagadamba.overrides.quotation_overrides.before_insert",
        "on_submit": "jagadamba.jagadamba.overrides.quotation_overrides.on_submit",
        "on_cancel": "jagadamba.jagadamba.overrides.quotation_overrides.update_referenced_lead",
        "on_update_after_submit": "jagadamba.jagadamba.overrides.quotation_overrides.update_referenced_lead",
        "validate": [
            "jagadamba.jagadamba.utils.set_cost_center_from_type",
            "jagadamba.jagadamba.overrides.quotation_overrides.validate",
        ],
    },
    "Sales Order": {
        "validate": [
            "jagadamba.jagadamba.utils.set_cost_center_from_type",
            "jagadamba.jagadamba.overrides.sales_order_overrides.validate",
        ],
    },
    "Project": {
        "validate": [
            "jagadamba.jagadamba.utils.fill_type_from_sales_order",
            "jagadamba.jagadamba.utils.set_cost_center_from_type",
        ],
    },
    "Material Request": {
        "validate": "jagadamba.jagadamba.utils.set_cost_center_from_type",
    },
    "Purchase Receipt": {
        "validate": "jagadamba.jagadamba.utils.set_cost_center_from_type",
    },
    "Sales Invoice": {
        "validate": "jagadamba.jagadamba.utils.set_cost_center_from_type",
    },
    "Purchase Invoice": {
        "validate": "jagadamba.jagadamba.utils.set_cost_center_from_type",
    },
    "Stock Entry": {
        "validate": "jagadamba.jagadamba.utils.set_cost_center_from_type",
    },
}

doctype_js = {
	"Quotation": "public/js/quotation.js",
	"Lead": "public/js/lead.js",
	"Opportunity": "public/js/opportunity.js",
	"Sales Order": "public/js/sales_order.js",
	"Project": "public/js/project.js",
	"BOM": "public/js/bom.js",
	"BOM Creator": "public/js/bom_creator.js",
	"Purchase Order": "public/js/purchase_order.js",
	"Prospect": "public/js/prospect.js",
	"Item": "public/js/item.js",
}
# Work Order, Job Card, Material Request, Purchase Receipt, Purchase Invoice, Sales Invoice and
# Stock Entry take their Type from the source document via sales_flow.js in jagadamba.bundle.js.
fixtures = [
    {
        "dt": "Custom HTML Block",
        "filters": [["name", "in", ["Production Dashboard", "Accounting Dashboard", "Sales Dashboard", "HR Overview", "Project Dashboard", "CRM Dashboard", "Desk Dashboard"]]],
    },
    {
        "dt": "Role",
        "filters": [["name", "in", ["Engineering Head", "Design Engineer", "Management", "Finance Manager", "Project Engineer", "Procurement Engineer", "Sales Executive", "Stores User", "Quality Engineer", "Production Engineer"]]],
    },
    {
        "dt": "Workflow State",
        "filters": [["name", "in", ["Draft", "Final Released", "Initial Released", "Cancelled", "Approved", "Rejected", "Pending PM Approval", "Pending Finance Approval", "Pending Management Approval", "Pending First Release", "First Released", "Pending Second Release", "Second Released", "Pending Third Release", "Third Released", "Pending Fourth Release", "Pending Final Release"]]],
    },
    {
        "dt": "Workflow Action Master",
        "filters": [["name", "in", ["Cancel", "Final Release", "Initial Release", "Revise", "Approve & Release", "Release", "Reject", "Submit for First Release", "First Release", "Submit for Second Release", "Second Release", "Submit for Third Release", "Third Release", "Submit for Fourth Release", "Submit for Final Release"]]],
    },
    {
        "dt": "Workflow",
        "filters": [["name", "in", ["Drawing Workflow", "Project Budget Approval", "BOM", "Material Request Approval", "Purchase Order Approval"]]],
    },
    {
        "dt": "Property Setter",
        "filters": [["name", "in", ["Employee-naming_series-options", "Employee-naming_series-default"]]],
    },
]

# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
doctype_list_js = {"BOM": "public/js/bom_list.js"}
doctype_tree_js = {"Item Group": "public/js/item_group_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "jagadamba/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "jagadamba.utils.jinja_methods",
# 	"filters": "jagadamba.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "jagadamba.install.before_install"
after_install = "jagadamba.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "jagadamba.uninstall.before_uninstall"
# after_uninstall = "jagadamba.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "jagadamba.utils.before_app_install"
# after_app_install = "jagadamba.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "jagadamba.utils.before_app_uninstall"
# after_app_uninstall = "jagadamba.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "jagadamba.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"jagadamba.tasks.all"
# 	],
# 	"daily": [
# 		"jagadamba.tasks.daily"
# 	],
# 	"hourly": [
# 		"jagadamba.tasks.hourly"
# 	],
# 	"weekly": [
# 		"jagadamba.tasks.weekly"
# 	],
# 	"monthly": [
# 		"jagadamba.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "jagadamba.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "jagadamba.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "jagadamba.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["jagadamba.utils.before_request"]
# after_request = ["jagadamba.utils.after_request"]

# Job Events
# ----------
# before_job = ["jagadamba.utils.before_job"]
# after_job = ["jagadamba.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"jagadamba.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

# Runs after custom fields have been synchronized; the setup records its own one-time marker.
after_migrate = "jagadamba.patches.setup_estimation.execute"

# On a fresh install, after_install precedes custom-field synchronization.
after_sync = "jagadamba.patches.setup_estimation.execute"
