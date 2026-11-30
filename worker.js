const PANEL_SUB_URL = 'https://panel.example.com:2096/sub/';
const LIVE_NODES_URL = 'https://raw.githubusercontent.com/USER/REPO/main/live_nodes.txt';
const PROFILE_TITLE = 'Снегурочка VPN';
const SUPPORT_URL = 'https://t.me/snegurochkavpn_bot';
const UPDATE_INTERVAL = '1';
const PINNED_NODES = [];
const BLACKLIST = [];

const b64 = (s) => btoa(String.fromCharCode(...new TextEncoder().encode(s)));
const links = (s) => (String(s || '').match(/vless:\/\/[^\s"'<>]+/gi) || []).map((x) => x.replace(/[),.;\]}]+$/g, ''));
const hostPort = (s) => { try { const u = new URL(s); return `${u.hostname.toLowerCase()}:${u.port || '443'}`; } catch { return null; } };
const bad = (s) => BLACKLIST.some((x) => s.toLowerCase().includes(String(x).toLowerCase()));
async function text(url) { try { const r = await fetch(url, { signal: AbortSignal.timeout(4000) }); return r.ok ? await r.text() : ''; } catch { return ''; } }
function decode(s) { try { const x = s.trim().replace(/\s+/g, ''); const bin = atob(x.replace(/-/g, '+').replace(/_/g, '/')); const out = new TextDecoder().decode(Uint8Array.from(bin, c => c.charCodeAt(0))); return out.includes('vless://') ? out : s; } catch { return s; } }
export default { async fetch(req) { if (req.method !== 'GET') return new Response('Method Not Allowed', { status: 405 }); const u = new URL(req.url); const p = u.pathname.split('/').filter(Boolean); const token = decodeURIComponent(p[0] === 'sub' ? p[1] || '' : p[0] || ''); if (!token) return new Response('Not found', { status: 404 }); let panel; try { panel = await fetch(PANEL_SUB_URL + encodeURIComponent(token), { signal: AbortSignal.timeout(8000) }); } catch { return new Response('Not found', { status: 404 }); } if (!panel.ok) return new Response(await panel.text(), { status: panel.status }); const main = links(await panel.text()); const live = links(await text(LIVE_NODES_URL)); const out = [], seen = new Set(); for (const x of [...main, ...PINNED_NODES, ...live]) { const hp = hostPort(x); if (hp && !seen.has(hp) && !bad(x)) { seen.add(hp); out.push(x); } } const h = { 'Content-Type': 'text/plain; charset=utf-8', 'profile-title': 'base64:' + b64(PROFILE_TITLE), 'profile-update-interval': UPDATE_INTERVAL, 'support-url': SUPPORT_URL, 'Cache-Control': 'no-store' }; const info = panel.headers.get('subscription-userinfo'); if (info) h['subscription-userinfo'] = info; return new Response(b64(out.join('\n')), { headers: h }); } };
