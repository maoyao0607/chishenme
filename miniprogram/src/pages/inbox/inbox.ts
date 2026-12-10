import { request } from '../../api';
import { Inbox, Notice, eventText, refreshBadges } from '../../orders';

Page({
  data: { rows: [] as (Notice & { text: string })[], error: '', page: 1, total: 0, loading: false },
  onShow() {
    void this.load(1);
  },
  onReachBottom() {
    if (!this.data.loading && this.data.rows.length < this.data.total) void this.load(this.data.page + 1);
  },
  async load(page: number) {
    this.setData({ loading: true });
    try {
      const { items, total } = await request<Inbox>('/notifications', 'GET', { page });
      const rows = items.map((row) => ({ ...row, text: eventText[row.kind] }));
      this.setData({ rows: page === 1 ? rows : [...this.data.rows, ...rows], error: '', page, total });
      void refreshBadges();
    } catch (error) {
      this.setData({ rows: [], total: 0, error: (error as Error).message });
    } finally {
      this.setData({ loading: false });
    }
  },
  async open(event: WechatMiniprogram.TouchEvent) {
    const { id, order } = event.currentTarget.dataset;
    try {
      await request('/notifications/' + id + '/read', 'POST');
      wx.navigateTo({ url: '/pages/order/detail?id=' + order });
    } catch (error) {
      this.setData({ error: (error as Error).message });
    }
  },
  async readAll() {
    try {
      await request('/notifications/read-all', 'POST');
      await this.load(1);
    } catch (error) {
      this.setData({ error: (error as Error).message });
    }
  }
});
