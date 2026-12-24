// Validate at request time. A public build must not need production secrets.
function endpoint(raw) {
  try {
    const url = new URL(raw);
    return url.protocol === 'https:' && !url.username && !url.password &&
      url.pathname === '/' && !url.search && !url.hash &&
      !/(^|\.)(example\.(com|net|org)|invalid|test|localhost)$/.test(url.hostname);
  } catch {
    return false;
  }
}
function secret(value) {
  return typeof value === 'string' && value.length >= 32 && value.trim() === value &&
    !/^(replace|example|placeholder|change[-_ ]?me|demo|<)/i.test(value) &&
    new Set(value).size >= 8;
}
export function configured(env) {
  return endpoint(env.NEXTAUTH_URL) && endpoint(env.INVENTORY_DASHBOARD_URL)
    && secret(env.NEXTAUTH_SECRET) && secret(env.BRIDGE_TOKEN)
    && env.NEXTAUTH_SECRET !== env.BRIDGE_TOKEN
    && /^[a-f0-9]{64}$/i.test(env.RELAY_KEY || '') && secret(env.RELAY_KEY)
    && /^postgres(?:ql)?:\/\//.test(env.DATABASE_URL || '');
}
export function ready(res) {
  if (configured(process.env)) return true;
  res.setHeader('Cache-Control','no-store');
  res.status(503).json({error:'Phone relay configuration incomplete. Use Studio on the desktop.'});
  return false;
}
