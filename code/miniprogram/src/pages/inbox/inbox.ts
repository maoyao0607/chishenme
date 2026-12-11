import { RequestError, request } from '../../api';
import { Inbox, Notice, eventText, orderStatus, refreshBadges, shortTime } from '../../orders';

type Row = Notice & {
  text: string; time: string; summary: string; stateLabel: string;
  title: string; body: string; icon: string; iconTone: string; unread: boolean;
};

const ICONS: Record<string, { icon: string; tone: string }> = {
  sent: { icon: 'restaurant_menu', tone: 'bg-light-primary text-light-on-primary' },
  accepted: { icon: 'check_circle', tone: 'bg-light-surface-container text-success' },
  rejected: { icon: 'cancel', tone: 'bg-light-error-container text-light-error' },
  cancelled: { icon: 'block', tone: 'bg-light-surface-container text-light-on-surface-variant' }
};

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
      const rows = items.map((row) => {
        const meta = ICONS[row.kind] || ICONS.cancelled;
        const other = row.order ? (row.order.other_name || '家庭成员') : '家庭成员';
        return {
          ...row,
          text: eventText[row.kind],
          time: shortTime(row.created_at),
          summary: row.order
            ? `${row.order.title || '点单'} · ${row.order.count} 道菜 · ${row.order.other_name || '家庭成员'}`
            : '这份点菜单已不可查看',
          stateLabel: row.order ? orderStatus[row.order.state] : '',
          title: row.order ? `${other} ${eventText[row.kind]}` : '点单通知',
          body: row.order ? `${row.order.title || '点单'} · ${row.order.count} 道菜` : '这份点菜单已不可查看',
          icon: meta.icon,
          iconTone: meta.tone,
          unread: !row.read_at
        };
      });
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
  },
  async subscribe() {
    try {
      const { template_id } = await request<{ template_id: string }>('/subscription-template');
      if (!template_id) return;
      wx.requestSubscribeMessage({
        tmplIds: [template_id],
        success: (result) => wx.showToast({
          title: result[template_id] === 'accept' ? '已允许提醒' : '仍可在站内查看点单', icon: 'none'
        }),
        fail: () => wx.showToast({ title: '仍可在站内查看点单', icon: 'none' })
      });
    } catch {
      wx.showToast({ title: '订阅提醒暂不可用', icon: 'none' });
    }
  }
});
