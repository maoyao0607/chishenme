import { request } from '../../api';
import { Order, OrderState, eventText, orderStatus, refreshBadges } from '../../orders';
import { images } from '../../recipes';

interface Event { kind: OrderState; note: string; actor_name: string; created_at: string }
interface Detail extends Order {
  sender_name: string;
  receiver_name: string;
  events: Event[];
}

Page({
  data: {
    id: '', order: null as Detail | null, label: '', note: '', busy: false, error: '',
    items: [] as (Order['items'][number] & { urls: string[] })[],
    events: [] as (Event & { text: string })[]
  },
  onLoad(options: Record<string, string | undefined>) {
    this.setData({ id: options.id || '' });
  },
  onShow() {
    void this.load();
  },
  async load() {
    try {
      const order = await request<Detail>('/orders/' + this.data.id);
      const items = await Promise.all(order.items.map(async (item) => ({
        ...item, urls: await images(item.media_ids)
      })));
      this.setData({ order, label: orderStatus[order.state], items, error: '',
        events: order.events.map((event) => ({ ...event, text: eventText[event.kind] })) });
    } catch (error) {
      this.setData({ order: null, items: [], events: [], error: (error as Error).message });
    }
  },
  note(event: WechatMiniprogram.Input) {
    this.setData({ note: event.detail.value });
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
