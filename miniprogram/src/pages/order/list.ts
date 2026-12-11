import { request } from '../../api';
import { Order, OrderState, Role, orderStatus, refreshBadges, shortTime } from '../../orders';
import { PageResult } from '../../recipes';

type Row = Order & { label: string; other_name: string; time: string };

Page({
  data: {
    role: 'received' as Role, state: '' as OrderState | '', orders: [] as Row[],
    error: '', page: 1, total: 0, loading: false, seq: 0
  },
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
    // 每次请求带序号：后发起的请求会作废旧响应，避免过期结果覆盖或重复追加。
    const seq = this.data.seq + 1;
    this.setData({ seq, loading: true });
    try {
      const { items, total } = await request<PageResult<Order>>('/orders', 'GET', {
        page, role, ...(state ? { state } : {})
      });
      if (this.data.seq !== seq) return;
      const rows = items.map((order) => ({
        ...order,
        label: orderStatus[order.state],
        other_name: (role === 'received' ? order.sender_name : order.receiver_name) || '家庭成员',
        time: shortTime(order.created_at)
      }));
      if (page === 1) {
        this.setData({ orders: rows, total, page, error: '' });
      } else {
        // 翻页时按 id 去重，避免同一页被重复追加。
        const seen = new Set(this.data.orders.map((row) => row.id));
        const merged = [...this.data.orders, ...rows.filter((row) => !seen.has(row.id))];
        this.setData({ orders: merged, total, page, error: '' });
      }
    } catch (error) {
      // 旧请求失败不得清空当前列表；仅当前请求的第一页失败才重置。
      if (this.data.seq !== seq) return;
      if (page === 1) {
        this.setData({ orders: [], total: 0, error: (error as Error).message });
      } else {
        this.setData({ error: (error as Error).message });
      }
    } finally {
      if (this.data.seq === seq) this.setData({ loading: false });
    }
  }
});
