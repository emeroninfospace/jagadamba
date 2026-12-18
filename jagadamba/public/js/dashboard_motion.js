/* global frappe */
// Motion and polish shared by the workspace dashboards (Custom HTML Blocks: Sales, Accounting,
// Production, Project, HR, CRM, and the Desk Dashboard on every role desk). Each block's script calls jagadamba.dashboard.enhance(root_element)
// once; this adds a stylesheet inside the block's shadow root and animates what the block renders:
// cards and panels rise in, bars grow, KPI numbers count up. It never changes the data or the
// block's own markup, and it stays still for people who ask their system for reduced motion.
(() => {
	"use strict";
	frappe.provide("jagadamba.dashboard");

	// Bars each dashboard draws with an inline width (horizontal) or height (vertical).
	const BARS_X = [".sl-funnel-fill", ".sl-bar-fill", ".ac-cat-bar", ".ac-aging-fill", ".jd-mini-bar-fill",
		".jd-op-bar", ".pj-status-bar", ".pj-progress-fill", ".cr-funnel-fill", ".cr-bar-fill", ".cr-stack-seg",
		".cr-team-meter i", ".dk-bar-fill"];
	const BARS_Y = [".sl-trend-bar", ".ac-trend-bar", ".cr-trend-bar", ".dk-col"];
	const COUNT_EXTRA = [".jd-vt-count"];

	const css = (p, id) => {
		const r = `#${id}`;
		return `
@keyframes jdm-rise { from { opacity: 0; transform: translateY(14px) scale(.985); } to { opacity: 1; transform: none; } }
@keyframes jdm-fade { from { opacity: 0; } to { opacity: 1; } }
@keyframes jdm-grow-x { from { transform: scaleX(0); } to { transform: scaleX(1); } }
@keyframes jdm-grow-y { from { transform: scaleY(0); } to { transform: scaleY(1); } }
@keyframes jdm-sheen { from { transform: translateX(-120%); } to { transform: translateX(220%); } }
@keyframes jdm-drift { 0%, 100% { background-position: 0% 50%; } 50% { background-position: 100% 50%; } }
@keyframes jdm-pie { from { opacity: 0; transform: rotate(-120deg) scale(.85); } to { opacity: 1; transform: none; } }
@keyframes jdm-spin { to { transform: rotate(360deg); } }

${r} .${p}-header { position: relative; padding: 22px 26px; border-radius: 18px; overflow: hidden; color: #fff;
	background: linear-gradient(120deg, #0b1f4d 0%, #12306f 45%, #1e40af 100%); background-size: 220% 220%;
	border-bottom: 3px solid #f97316; animation: jdm-drift 18s ease-in-out infinite, jdm-fade .5s ease both;
	box-shadow: 0 14px 34px -18px rgba(11, 31, 77, .8); }
${r} .${p}-header::before { content: ""; position: absolute; right: -60px; top: -80px; width: 260px; height: 260px;
	border-radius: 50%; background: radial-gradient(circle, rgba(249,115,22,.22), transparent 70%); pointer-events: none; }
${r} .${p}-eyebrow { color: #fb923c !important; letter-spacing: .14em; font-weight: 700; }
${r} .${p}-title { color: #fff !important; -webkit-text-fill-color: #fff; background: none; }
${r} .jdm-subtitle { display: block; margin-top: 4px; font-size: 12.5px; color: rgba(255,255,255,.72); }
${r} .${p}-header-right { position: relative; }
${r} .${p}-header-right > span { color: rgba(255,255,255,.8) !important; background: none !important; border: 0 !important; }
${r} .${p}-header-right :is(select, button, input) { color: #fff !important;
	background: rgba(255,255,255,.1) !important; border: 1px solid rgba(255,255,255,.22) !important; box-shadow: none !important; }
${r} .${p}-header-right :is(select, button):hover { background: rgba(255,255,255,.18) !important; }
${r} .${p}-header-right option { color: #111827; }
${r} .jdm-company { padding: 7px 10px; border-radius: 8px; font: inherit; font-size: 12.5px; font-weight: 600;
	max-width: 230px; cursor: pointer; outline: none; }
${r} .${p}-header-right input::placeholder { color: rgba(255,255,255,.6); }
${r} .${p}-section-label { animation: jdm-fade .6s ease both; animation-delay: .1s; }

${r} .${p}-kpi { border-radius: var(--radius, 14px); will-change: transform;
	box-shadow: var(--shadow), 0 10px 28px -18px color-mix(in srgb, var(--text-1) 45%, transparent);
	transition: transform .28s cubic-bezier(.2,.8,.2,1), box-shadow .28s;
	animation: jdm-rise .65s cubic-bezier(.2,.8,.2,1) backwards; animation-delay: calc(var(--jdm-i, 0) * 70ms); }
${r} .${p}-kpi:hover { transform: translateY(-4px); box-shadow: var(--shadow-hover),
	0 18px 36px -18px color-mix(in srgb, var(--text-1) 55%, transparent); }
${r} .${p}-kpi-accent { display: none; }
${r} .${p}-kpi:is(.blue, .emerald, .amber, .violet, .rose, .teal, .indigo),
${r} .${p}-kpi:has(> .${p}-kpi-icon) { position: relative; overflow: hidden; border: 0;
	background: var(--jdm-tile, linear-gradient(135deg, #12306f, #2563eb)) !important; }
${r} .${p}-kpi:is(.blue, .emerald, .amber, .violet, .rose, .teal, .indigo) :is(span, div, b, small, strong),
${r} .${p}-kpi:has(> .${p}-kpi-icon) :is(span, div, b, small, strong) { color: #fff !important; }
${r} .${p}-kpi .${p}-kpi-label { opacity: .85; font-weight: 600; }
${r} .${p}-kpi .${p}-kpi-sub { opacity: .78; }
${r} .${p}-kpi::before { content: ""; position: absolute; right: -28px; bottom: -38px; width: 110px; height: 110px;
	border-radius: 50%; background: rgba(255,255,255,.08); pointer-events: none; }
${r} .${p}-kpi.blue { --jdm-tile: linear-gradient(135deg, #0b1f4d, #1e40af); }
${r} .${p}-kpi.indigo { --jdm-tile: linear-gradient(135deg, #1d4ed8, #3b82f6); }
${r} .${p}-kpi.emerald, ${r} .${p}-kpi:has(> .green) { --jdm-tile: linear-gradient(135deg, #047857, #10b981); }
${r} .${p}-kpi.amber, ${r} .${p}-kpi:has(> .amber) { --jdm-tile: linear-gradient(135deg, #c2410c, #f97316); }
${r} .${p}-kpi.violet { --jdm-tile: linear-gradient(135deg, #5b21b6, #8b5cf6); }
${r} .${p}-kpi.rose, ${r} .${p}-kpi:has(> .pink) { --jdm-tile: linear-gradient(135deg, #b91c1c, #ef4444); }
${r} .${p}-kpi.teal { --jdm-tile: linear-gradient(135deg, #0f766e, #14b8a6); }
${r} .${p}-kpi:has(> .blue) { --jdm-tile: linear-gradient(135deg, #0b1f4d, #1e40af); }
${r} .jdm-kpi-icon, ${r} .${p}-kpi-icon { position: absolute; top: 12px; right: 12px; width: 34px; height: 34px;
	border-radius: 10px; display: flex; align-items: center; justify-content: center; color: #fff;
	background: rgba(255,255,255,.18) !important; box-shadow: inset 0 0 0 1px rgba(255,255,255,.22); }
${r} .${p}-kpi-label { display: block; padding-right: 40px; }
@media (min-width: 901px) {
	${r} .${p}-kpi-row:has(> :nth-child(7)) { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}
${r} .${p}-kpi > :not(.jdm-kpi-icon):not(.${p}-kpi-icon) { position: relative; z-index: 1; }
${r} .${p}-kpi-val { font-variant-numeric: tabular-nums; }

${r} .${p}-panel { border-radius: var(--radius, 14px); transition: box-shadow .3s, transform .3s;
	animation: jdm-rise .7s cubic-bezier(.2,.8,.2,1) backwards; animation-delay: calc(.12s + var(--jdm-i, 0) * 60ms); }
${r} .${p}-panel:hover { box-shadow: var(--shadow-hover); }
${r} .${p}-panel-title { font-weight: 700; letter-spacing: .01em; }
${r} .jdm-row { animation: jdm-rise .45s cubic-bezier(.2,.8,.2,1) backwards; animation-delay: calc(var(--jdm-i, 0) * 35ms); }

${r} :is(${BARS_X.join(", ")}) { transform-origin: left center; position: relative; overflow: hidden;
	animation: jdm-grow-x 1.1s cubic-bezier(.2,.8,.2,1) backwards; animation-delay: calc(.2s + var(--jdm-i, 0) * 60ms); }
${r} :is(${BARS_X.join(", ")})::after { content: ""; position: absolute; inset: 0; width: 40%;
	background: linear-gradient(90deg, transparent, rgba(255,255,255,.35), transparent);
	animation: jdm-sheen 1.4s ease-out both; animation-delay: calc(1.1s + var(--jdm-i, 0) * 60ms); pointer-events: none; }
${r} :is(${BARS_Y.join(", ")}) { transform-origin: bottom center;
	animation: jdm-grow-y .9s cubic-bezier(.2,.8,.2,1) backwards; animation-delay: calc(.2s + var(--jdm-i, 0) * 45ms); }
${r} :is(${BARS_Y.join(", ")}):hover { filter: brightness(1.12) saturate(1.1); }

${r} [id$="Pie"] { -webkit-mask: radial-gradient(circle, transparent 56%, #000 57%); mask: radial-gradient(circle, transparent 56%, #000 57%);
	animation: jdm-pie .9s cubic-bezier(.2,.8,.2,1) backwards; animation-delay: .2s; }
${r} .jdm-spin svg { animation: jdm-spin .7s linear infinite; }

@media (prefers-reduced-motion: reduce) {
	${r} *, ${r} *::after { animation: none !important; transition: none !important; }
}`;
	};

	// The text a counting number shows at `fraction` (0..1) of the way to `text`: "AED 58.8K" at 0.5 is
	// "AED 29.4K", keeping prefix, suffix, decimals and thousands commas. Null when there is nothing to count.
	const NUMBER = /-?[\d,]*\.?\d+/;
	jagadamba.dashboard.frame_text = function (text, fraction) {
		const match = (text || "").match(NUMBER);
		if (!match) return null;
		const raw = match[0], target = parseFloat(raw.replace(/,/g, ""));
		if (!isFinite(target) || target === 0) return null;
		if (fraction >= 1) return text;
		const decimals = (raw.split(".")[1] || "").length;
		const value = target * fraction;
		const [whole, frac] = Math.abs(value).toFixed(decimals).split(".");
		const grouped = raw.includes(",") ? whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",") : whole;
		return text.slice(0, match.index) + (value < 0 ? "-" : "") + grouped + (frac ? "." + frac : "")
			+ text.slice(match.index + raw.length);
	};

	function count_up(el) {
		const text = el.textContent;
		const node = el.firstChild && el.firstChild.nodeType === 3 && !el.firstChild.nextSibling ? el.firstChild : null;
		if (!node || jagadamba.dashboard.frame_text(text, 0) === null) return;
		const started = performance.now(), run = (el.__jdm_run = (el.__jdm_run || 0) + 1);
		const step = now => {
			if (el.__jdm_run !== run || node.parentNode !== el) return;
			const t = Math.min(1, (now - started) / 900);
			// Writing the text node's value is a characterData change, which the observer ignores.
			node.nodeValue = jagadamba.dashboard.frame_text(text, 1 - Math.pow(1 - t, 3));
			if (t < 1) requestAnimationFrame(step);
		};
		requestAnimationFrame(step);
	}

	// A small line icon for a KPI tile, picked from its label.
	const ICON_PATHS = [
		[/revenue|sales value|amount|value|profit|budget|cost|expense|receivable|payable|cash|paid|invoice|billing/i,
			'<path d="M12 1v22M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/>'],
		[/lead|customer|employee|people|team|user|staff/i,
			'<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>'],
		[/complete|won|converted|approved|done|deliver/i, '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><path d="M22 4 12 14.01l-3-3"/>'],
		[/overdue|lost|reject|hold|late|risk/i,
			'<circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/>'],
		[/pending|open|active|progress|working|today|leave|time/i, '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>'],
		[/order|quotation|ocs|bom|stock|item|work|job|material/i,
			'<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><path d="M3.27 6.96 12 12.01l8.73-5.05M12 22.08V12"/>'],
	];
	const CHART = '<path d="M18 20V10M12 20V4M6 20v-6"/>';
	jagadamba.dashboard.kpi_icon = function (label) {
		const hit = ICON_PATHS.find(([re]) => re.test(label || ""));
		return `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
			stroke-linecap="round" stroke-linejoin="round">${hit ? hit[1] : CHART}</svg>`;
	};

	// The company a dashboard shows. Users with more than one company pick it in the header; the
	// choice is remembered in this browser and shared by all the dashboards.
	const COMPANY_KEY = "jagadamba_dashboard_company";
	const default_company = () => (frappe.defaults && frappe.defaults.get_user_default && frappe.defaults.get_user_default("Company"))
		|| (frappe.boot && frappe.boot.sysdefaults && frappe.boot.sysdefaults.company) || "";
	const stored_company = () => { try { return localStorage.getItem(COMPANY_KEY) || ""; } catch (e) { return ""; } };

	// The company a block should load: its header picker's value, else the remembered or default company.
	jagadamba.dashboard.company = function (root) {
		const picker = root && root.querySelector && root.querySelector(".jdm-company");
		return picker ? picker.value : stored_company() || default_company();
	};

	function company_picker(dash, p) {
		const right = dash.querySelector(`.${p}-header-right`);
		// The Production dashboard has its own company filter (with "All Companies").
		const own = dash.querySelector('select[id$="CompanySelect"]');
		if (own) {
			own.addEventListener("change", () => set_company_title(dash, p, own.value || __("All Companies")));
			return;
		}
		if (!right) return;
		const picker = document.createElement("select");
		picker.className = "jdm-company";
		picker.title = __("Company");
		const current = stored_company() || default_company();
		if (current) picker.add(new Option(current, current));
		right.prepend(picker);

		const fill = frappe.db && frappe.db.get_list
			? frappe.db.get_list("Company", {fields: ["name"], order_by: "name asc", limit: 50}) : Promise.resolve([]);
		fill.then(rows => {
			const names = (rows || []).map(row => row.name);
			if (!names.length) return;
			picker.innerHTML = "";
			names.forEach(name => picker.add(new Option(name, name)));
			if (names.includes(current)) {
				picker.value = current;
			} else {
				// The remembered company is gone or not allowed: fall back and reload.
				picker.value = names.includes(default_company()) ? default_company() : names[0];
				picker.dispatchEvent(new Event("change"));
			}
		}).catch(() => {});

		picker.addEventListener("change", () => {
			try { localStorage.setItem(COMPANY_KEY, picker.value); } catch (e) { /* private window */ }
			set_company_title(dash, p, picker.value);
			const refresh = dash.querySelector('[id$="RefreshBtn"]');
			if (refresh) refresh.click();
		});
	}

	function set_company_title(dash, p, company) {
		const title = dash.querySelector(`.${p}-title`);
		if (title && company) title.textContent = company;
	}

	// Header in the dashboard style: "PROJECT DASHBOARD" eyebrow, the company as the title, a subtitle.
	function brand_header(dash, p) {
		const title = dash.querySelector(`.${p}-title`), eyebrow = dash.querySelector(`.${p}-eyebrow`);
		if (!title || !eyebrow) return;
		const name = title.textContent.trim();
		const section = name.replace(/\s*(dashboard|overview)$/i, "").trim() || name;
		const own = dash.querySelector('select[id$="CompanySelect"]');
		const company = own ? own.value || __("All Companies") : stored_company() || default_company();
		eyebrow.textContent = `${section} Dashboard`.toUpperCase();
		set_company_title(dash, p, company);
		const sub = document.createElement("span");
		sub.className = "jdm-subtitle";
		sub.textContent = `${section} performance at a glance`;
		title.after(sub);
	}

	function stagger(scope, selectors) {
		for (const selector of selectors) {
			scope.querySelectorAll(selector).forEach((el, i) => el.style.setProperty("--jdm-i", Math.min(i, 14)));
		}
	}

	jagadamba.dashboard.enhance = function (root) {
		const dash = root && root.querySelector && root.querySelector('[class$="-dash"], [class*="-dash "]');
		if (!dash || !dash.id || dash.__jdm) return;
		dash.__jdm = true;
		const p = [...dash.classList].find(c => /^[a-z]{2}-dash$/.test(c)).slice(0, 2);
		const style = document.createElement("style");
		style.textContent = css(p, dash.id);
		(root.appendChild ? root : dash).appendChild(style);

		brand_header(dash, p);
		company_picker(dash, p);
		// Tiles get an icon; a dashboard that draws its tiles after loading gets them as they appear.
		const add_icons = scope => scope.querySelectorAll(`.${p}-kpi`).forEach(kpi => {
			if (kpi.querySelector(`.${p}-kpi-icon, .jdm-kpi-icon`)) return;
			const icon = document.createElement("span");
			icon.className = "jdm-kpi-icon";
			const label = kpi.querySelector(`.${p}-kpi-label`);
			icon.innerHTML = jagadamba.dashboard.kpi_icon(label ? label.textContent : "");
			kpi.appendChild(icon);
		});
		add_icons(dash);

		const values = [`.${p}-kpi-val`, ...COUNT_EXTRA];
		const rows = [`.${p}-panel [class$="-row"]`, `.${p}-panel tbody tr`];
		const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
		stagger(dash, [`.${p}-kpi`, `.${p}-panel`, ...BARS_X, ...BARS_Y]);

		const observer = new MutationObserver(mutations => {
			const counted = new Set(), parents = new Set();
			for (const m of mutations) {
				const target = m.target.nodeType === 1 ? m.target : m.target.parentElement;
				if (!target) continue;
				if (values.some(s => target.matches(s))) counted.add(target);
				m.addedNodes.forEach(node => {
					if (node.nodeType !== 1) return;
					parents.add(node.parentElement || target);
					values.forEach(s => node.matches(s) ? counted.add(node) : node.querySelectorAll(s).forEach(v => counted.add(v)));
				});
			}
			parents.forEach(parent => {
				if (!parent) return;
				stagger(parent, [`.${p}-kpi`, `.${p}-panel`, ...BARS_X, ...BARS_Y]);
				add_icons(parent);
				[...parent.children].forEach((child, i) => {
					if (rows.some(s => child.matches(s))) {
						child.classList.add("jdm-row");
						child.style.setProperty("--jdm-i", Math.min(i, 14));
					}
				});
			});
			if (!reduced) counted.forEach(count_up);
		});
		observer.observe(dash, {childList: true, subtree: true});

		// The refresh button spins until the block has redrawn.
		const refresh = dash.querySelector('[id$="RefreshBtn"]');
		if (refresh) refresh.addEventListener("click", () => {
			refresh.classList.add("jdm-spin");
			setTimeout(() => refresh.classList.remove("jdm-spin"), 900);
		});
	};
})();
