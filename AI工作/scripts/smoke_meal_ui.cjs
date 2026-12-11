const assert = require('node:assert/strict');
const api = require('../../code/miniprogram/dist/api.js');
const pendingRequests = [];
let page;

global.Page = (definition) => {
  page = definition;
  definition.setData = (update) => Object.assign(definition.data, update);
};
global.wx = {
  getStorageSync: () => undefined,
  setStorageSync: () => {},
};
api.request = (_path, _method, params) => new Promise((resolve) => {
  pendingRequests.push({ params, resolve });
});

async function main() {
  require('../../code/miniprogram/dist/pages/home/home.js');
  page.data.search = 'old';
  const older = page.load(1);
  page.data.search = 'new';
  const newer = page.load(1);
  const [oldRequest, newRequest] = pendingRequests;
  assert.equal(oldRequest.params.search, 'old');
  assert.equal(newRequest.params.search, 'new');
  const pageResult = (id) => ({ total: 1, items: [{ id, status: 'published', media_ids: [] }] });
  newRequest.resolve(pageResult('new'));
  await newer;
  assert.equal(page.data.dishes[0].id, 'new');
  oldRequest.resolve(pageResult('old'));
  await older;
  assert.equal(page.data.search, 'new');
  assert.equal(page.data.dishes[0].id, 'old');
  console.log('Confirmed: an older recipe response replaces the current search results.');

  const requests = [];
  api.request = async (path) => {
    requests.push(path);
    throw new api.RequestError('Recipient left', 409, 'RECEIVER_UNAVAILABLE');
  };
  require('../../code/miniprogram/dist/pages/order/create.js');
  Object.assign(page.data, {
    busy: false,
    key: 'mock-draft',
    receiverId: 'member-old',
    recipients: [{ id: 'member-old' }],
    selected: [{ dish_id: 'dish', quantity: 1, note: '', name: 'Dish' }],
  });
  await page.send();
  assert.equal(page.data.pending, null);
  assert.equal(page.data.receiverId, 'member-old');
  assert.equal(page.data.recipients[0].id, 'member-old');
  await page.send();
  assert.deepEqual(requests, ['/orders', '/orders']);
  console.log('Confirmed: recipient-unavailable leaves the stale selection eligible for retry.');

  let saved;
  api.request = async (path, method, payload) => {
    assert.equal(path, '/dishes/existing-dish');
    if (method === 'GET') throw new Error('Temporary connection failure');
    assert.equal(method, 'PUT');
    saved = payload;
  };
  global.wx.showToast = () => {};
  global.wx.navigateBack = () => {};
  require('../../code/miniprogram/dist/pages/dish/edit.js');
  await page.onLoad({ id: 'existing-dish' });
  assert.equal(page.data.error, 'Temporary connection failure');
  assert.equal(page.data.busy, false);
  page.data.name = 'New name';
  page.data.category = 'New category';
  await page.save();
  assert.deepEqual(saved, {
    name: 'New name', category: 'New category', description: '', douyin_url: '', media_ids: [], tags: [],
  });
  console.log('Confirmed: a failed recipe load still allows a full update with empty fields.');
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
