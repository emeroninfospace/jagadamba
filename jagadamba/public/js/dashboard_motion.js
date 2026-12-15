/* global frappe */
// Motion and polish shared by the workspace dashboards (Custom HTML Blocks: Sales, Accounting,
// Production, Project, HR, CRM). Each block's script calls jagadamba.dashboard.enhance(root_element)
// once; this adds a stylesheet inside the block's shadow root and animates what the block renders:
// cards and panels rise in, bars grow, KPI numbers count up. It never changes the data or the
// block's own markup, and it stays still for people who ask their system for reduced motion.
(() => {
	"use strict";
	frappe.provide("jagadamba.dashboard");

	// Bars each dashboard draws with an inline width (horizontal) or height (vertical).
	const BARS_X = [".sl-funnel-fill", ".sl-bar-fill", ".ac-cat-bar", ".ac-aging-fill", ".jd-mini-bar-fill",
		".jd-op-bar", ".pj-status-bar", ".pj-progress-fill", ".cr-funnel-fill", ".cr-bar-fill", ".cr-stack-seg",
		".cr-team-meter i"];
	const BARS_Y = [".sl-trend-bar", ".ac-trend-bar", ".cr-trend-bar"];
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

${r} .${p}-header { position: relative; padding: 18px 22px; border-radius: 18px; overflow: hidden;
	background: linear-gradient(120deg, color-mix(in srgb, var(--c-blue) 12%, var(--surface)),
		color-mix(in srgb, var(--c-violet, var(--c-blue)) 9%, var(--surface)) 45%,
		color-mix(in srgb, var(--c-emerald, var(--c-teal)) 10%, var(--surface)));
	background-size: 220% 220%; animation: jdm-drift 16s ease-in-out infinite, jdm-fade .5s ease both;
	box-shadow: var(--shadow); }
${r} .${p}-title { background: linear-gradient(90deg, var(--text-1) 0%, var(--text-1) 55%, var(--c-blue) 100%);
	-webkit-background-clip: text; background-clip: text; color: transparent; }
${r} .${p}-section-label { animation: jdm-fade .6s ease both; animation-delay: .1s; }

${r} .${p}-kpi { border-radius: var(--radius, 14px); will-change: transform;
	box-shadow: var(--shadow), 0 10px 28px -18px color-mix(in srgb, var(--text-1) 45%, transparent);
	transition: transform .28s cubic-bezier(.2,.8,.2,1), box-shadow .28s;
	animation: jdm-rise .65s cubic-bezier(.2,.8,.2,1) backwards; animation-delay: calc(var(--jdm-i, 0) * 70ms); }
${r} .${p}-kpi:hover { transform: translateY(-4px); box-shadow: var(--shadow-hover),
	0 18px 36px -18px color-mix(in srgb, var(--text-1) 55%, transparent); }
${r} .${p}-kpi-accent { width: 4px; background-image: linear-gradient(180deg, rgba(255,255,255,.35), transparent); }
${r} .${p}-kpi-val { font-variant-numeric: tabular-nums; }

${r} .${p}-panel { border-radius: var(--radius, 14px); transition: box-shadow .3s, transform .3s;
	animation: jdm-rise .7s cubic-bezier(.2,.8,.2,1) backwards; animation-delay: calc(.12s + var(--jdm-i, 0) * 60ms); }
${r} .${p}-panel:hover { box-shadow: var(--shadow-hover); }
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
				stagger(parent, [...BARS_X, ...BARS_Y]);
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
