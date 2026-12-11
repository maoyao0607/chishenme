import { RequestError, request } from '../../api';
import { Order, OrderState, eventText, orderStatus, refreshBadges, shortTime } from '../../orders';
import { imageMap } from '../../recipes';

const BADGES: Record<OrderState, string> = {
  sent: 'bg-light-secondary-container text-light-on-secondary-container',
  accepted: 'bg-light-tertiary-container text-light-on-tertiary-container',
  rejected: 'bg-light-error-container text-light-error',
  cancelled: 'bg-light-surface-container text-light-on-surface-variant'
};

interface Event { kind: OrderState; note: string; actor_name: string; created_at: string }
interface Detail extends Order {
  sender_name: string;
  receiver_name: string;
  events: Event[];
}
type DetailItem = Order['items'][number] & { urls: string[]; imagesDone: boolean };

Page({
  data: {
    id: '', order: null as Detail | null, label: '', note: '', busy: false, error: '', seq: 0,
    senderInitial: '', receiverInitial: '', badgeClass: '', createdText: '', receiverIsSelf: false,
    itemCount: 0, qtyCount: 0,
    items: [] as DetailItem[],
    events: [] as (Event & { text: string; time: string })[]
  },
  onLoad(options: Record<string, string | undefined>) {
    this.setData({ id: options.id || '' });
  },
  onShow() {
    void this.load();
  },
  async load() {
    const seq = this.data.seq + 1;
    this.setData({ seq });
    try {
      const order = await request<Detail>('/orders/' + this.data.id);
      if (this.data.seq !== seq) return;
      this.setData({
        order,
        label: orderStatus[order.state],
        badgeClass: BADGES[order.state] || BADGES.cancelled,
        createdText: shortTime(order.created_at),
        receiverIsSelf: order.role === 'received',
        itemCount: order.items.length,
        qtyCount: order.items.reduce((sum, item) => sum + (Number(item.quantity) || 0), 0),
        senderInitial: (order.sender_name || '家').slice(0, 1),
        receiverInitial: (order.receiver_name || '家').slice(0, 1),
        error: '',
        items: order.items.map((item) => ({ ...item, urls: [], imagesDone: false })),
        events: order.events.map((event) => ({ ...event, text: eventText[event.kind], time: shortTime(event.created_at) }))
      });
      void this.loadImages(order.items, seq);
    } catch (error) {
      if (this.data.seq !== seq) return;
      const message = error instanceof RequestError && error.status === 404
        ? '这份点菜单已不可查看'
        : (error as Error).message;
      this.setData({ order: null, items: [], events: [], error: message });
    }
  },
  async loadImages(items: Order['items'], seq: number) {
    try {
      const ids: string[] = [];
      for (const item of items) ids.push(...item.media_ids);
      const urls = await imageMap(ids);
      if (this.data.seq !== seq) return;
      this.setData({
        items: this.data.items.map((item) => ({
          ...item,
          urls: item.media_ids.map((id) => urls[id]).filter((url): url is string => Boolean(url)),
          imagesDone: true
        }))
      });
    } catch {
      if (this.data.seq !== seq) return;
      this.setData({ items: this.data.items.map((item) => ({ ...item, imagesDone: true })) });
    }
  },
  note(event: WechatMiniprogram.Input) {
    this.setData({ note: event.detail.value });
  },
  goBack() {
    wx.navigateBack({ fail: () => { wx.switchTab({ url: '/pages/order/list' }); } });
  },
  async act(event: WechatMiniprogram.TouchEvent) {
    if (this.data.busy) return;
    const action = String(event.currentTarget.dataset.action);
    this.setData({ busy: true });
    try {
      const path = '/orders/' + this.data.id;
      if (action === 'cancel') await request(path + '/cancel', 'POST');
      else await request(path + '/respond', 'POST', { action, note: this.data.note });
      await this.load();
      void refreshBadges();
    } catch (error) {
      await this.load();
      this.setData({ error: (error as Error).message });
    } finally {
      this.setData({ busy: false });
    }
  }
});
