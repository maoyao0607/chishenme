import { request } from '../../api';
import { Order, OrderState, Role, orderStatus, refreshBadges } from '../../orders';
import { PageResult } from '../../recipes';

Page({
  data: { role: 'received' as Role, state: '' as OrderState | '', orders: [] as (Order & { label: string })[],
    error: '', page: 1, total: 0, loading: false },
  onShow() {
    void this.load(1);
    void refreshBadges();
  },
  onReachBottom() {
    if (!this.data.loading && this.data.orders.length < this.data.total) void this.load(this.data.page + 1);
  },
  pickRole(event: WechatMiniprogram.TouchEvent) {
    this.setData({ role: event.currentTarget.dataset.role as Role });
    void this.load(1);
  },
  pickState(event: WechatMiniprogram.TouchEvent) {
    const state = event.currentTarget.dataset.state as OrderState;
    this.setData({ state: this.data.state === state ? '' : state });
    void this.load(1);
  },
  async load(page: number) {
    const { role, state } = this.data;
    this.setData({ loading: true });
    try {
      const { items, total } = await request<PageResult<Order>>('/orders', 'GET', {
        page, role, ...(state ? { state } : {})
      });
      if (role !== this.data.role || state !== this.data.state) return;
      const rows = items.map((order) => ({ ...order, label: orderStatus[order.state] }));
      this.setData({ orders: page === 1 ? rows : [...this.data.orders, ...rows], total, page, error: '' });
    } catch (error) {
      this.setData({ orders: [], total: 0, error: (error as Error).message });
    } finally {
      this.setData({ loading: false });
    }
  }
});
