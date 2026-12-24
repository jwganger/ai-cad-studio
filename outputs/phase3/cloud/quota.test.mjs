import test from 'node:test';
import assert from 'node:assert/strict';
import {limiter} from './lib/quota.mjs';

test('reads and writes share an identity budget, with bounded refill', () => {
  const allow = limiter(2, 1, 2);
  assert.ok(allow('Example', 0));
  assert.ok(allow(' example ', 0));
  assert.equal(allow('EXAMPLE', 999), false);
  assert.ok(allow('other', 999));
  assert.equal(allow('extra', 1000), false);
  assert.ok(allow('example', 1000));
  assert.equal(allow('example', 0), false);
  assert.ok(allow('extra', 3000));
});
