// Additional per-worker bound before request decoding or relay polling.
// Keep upload bursts possible. Never save a client identifier to disk.
import {createHash} from 'node:crypto';

export function limiter(capacity = 512, refillPerSecond = 8, maxUsers = 256) {
  const buckets = new Map();
  return (email, now = performance.now()) => {
    const key = createHash('sha256').update(email.trim().toLowerCase()).digest('hex');
    let bucket = buckets.get(key);
    if (!bucket) {
      if (buckets.size >= maxUsers) {
        for (const [id, entry] of buckets) {
          if (now - entry.at >= 1000 * capacity / refillPerSecond) buckets.delete(id);
        }
        if (buckets.size >= maxUsers) return false;
      }
      bucket = {tokens: capacity, at: now};
      buckets.set(key, bucket);
    }
    const elapsed = Math.max(0, now - bucket.at);
    bucket.at = Math.max(bucket.at, now);
    bucket.tokens = Math.min(capacity, bucket.tokens + elapsed * refillPerSecond / 1000);
    if (bucket.tokens < 1) return false;
    bucket.tokens -= 1;
    return true;
  };
}

export const admit = limiter();
