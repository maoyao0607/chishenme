import { RequestError, request } from '../../api';
import { Inbox, Notice, eventText, orderStatus, refreshBadges, shortTime } from '../../orders';

type Row = Notice & { text: string; time: string; summary: string; stateLabel: string };

Page({
  data: { rows: [] as Row[], error: '', page: 1, total: 0, loading: false },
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
      const rows = items.map((row) => ({
        ...row,
        text: eventText[row.kind],
        time: shortTime(row.created_at),
        summary: row.order
          ? `${row.order.title || '点单'} · ${row.order.count} 道菜 · ${row.order.other_name || '家庭成员'}`
          : '这份点菜单已不可查看',
        stateLabel: row.order ? orderStatus[row.order.state] : ''
      }));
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
    } catch (error) {
      // 消息本身失效不影响点单是否还能查看，继续跳转由详情页给出结论。
      if (!(error instanceof RequestError) || error.status !== 404) {
        this.setData({ error: (error as Error).message });
        return;
      }
    }
    wx.navigateTo({ url: '/pages/order/detail?id=' + order });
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
