import { RequestError, request } from '../../api';
import { Order, OrderState, eventText, orderStatus, refreshBadges } from '../../orders';
import { imageMap } from '../../recipes';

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
    items: [] as DetailItem[],
    events: [] as (Event & { text: string })[]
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
        error: '',
        items: order.items.map((item) => ({ ...item, urls: [], imagesDone: false })),
        events: order.events.map((event) => ({ ...event, text: eventText[event.kind] }))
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
