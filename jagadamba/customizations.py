"""Applies the app's customization files (jagadamba/custom/*.json) only when they change.

Frappe re-applies every customization file on every migrate: each custom field is rewritten,
each property setter re-inserted (clearing its DocType's cache), the DocType validated and its
table compared with the database. With 25 files that is most of this app's migrate time, even
when nothing changed. The files are marked `sync_on_migrate: 0`; this runs from `after_migrate`
(after fixtures, as Frappe's own sync did) and applies a file only when its content differs from
the last one applied, remembered as a hash. A fresh install still applies them all through Frappe.

To re-apply every file, e.g. after someone changed a field by hand:
	bench --site <site> execute jagadamba.customizations.sync --kwargs "{'force': True}"
"""
import hashlib
import json
import os

import frappe

HASH_KEY = "jagadamba_customization_hash:"


def custom_folder():
	return frappe.get_app_path("jagadamba", "jagadamba", "custom")


def sync(force=False):
	from frappe.modules.utils import sync_customizations_for_doctype

	folder = custom_folder()
	for filename in sorted(os.listdir(folder)):
		if not filename.endswith(".json"):
			continue
		with open(os.path.join(folder, filename), "rb") as f:
			raw = f.read()
		digest = hashlib.sha256(raw).hexdigest()
		key = HASH_KEY + filename
		if not force and frappe.db.get_global(key) == digest:
			continue
		sync_customizations_for_doctype(json.loads(raw), folder, filename)
		frappe.db.set_global(key, digest)
