import { request, RequestError } from '../../api';
import { Order } from '../../orders';
import { Dish, PageResult } from '../../recipes';

interface Recipient { id: string; nickname: string; self: boolean }
interface Item { dish_id: string; quantity: number; note: string; name: string }
interface Payload { receiver_id: string; note: string; items: Omit<Item, 'name'>[] }
interface Pending { key: string; payload: Payload }
interface Draft { receiverId: string; note: string; selected: Item[]; pending: Pending | null }

Page({
  data: {
    key: '', dishId: '', dishes: [] as Dish[], recipients: [] as Recipient[],
    selected: [] as Item[], receiverId: '', note: '', pending: null as Pending | null,
    busy: true, error: ''
  },
  async onLoad(options: Record<string, string | undefined>) {
    try {
      const profile = await request<{family: {id: string; member_id: string} | null}>('/me');
      if (!profile.family) throw new Error('请先加入家庭');
      const key = 'meal.draft.' + profile.family.id + '.' + profile.family.member_id;
      const saved = wx.getStorageSync(key) as Draft | undefined;
      this.setData({ key, dishId: options.dish || '', selected: saved?.selected || [],
        receiverId: saved?.receiverId || '', note: saved?.note || '', pending: saved?.pending || null });
      const [first, members] = await Promise.all([
        request<PageResult<Dish>>('/dishes', 'GET', { page_size: 100 }),
        request<{ items: Recipient[] }>('/families/current/members')
      ]);
      const dishes = [...first.items];
      for (let page = 2; dishes.length < first.total; page += 1) {
        const next = await request<PageResult<Dish>>('/dishes', 'GET', { page_size: 100, page });
        if (!next.items.length) break;
        dishes.push(...next.items);
      }
      this.setData({ dishes: dishes.filter((dish) => dish.orderable), recipients: members.items.filter((member) => !member.self) });
      if (this.data.dishId && !this.data.pending) this.addDish(this.data.dishId);
    } catch (error) {
      this.setData({ error: (error as Error).message });
    } finally {
      this.setData({ busy: false });
    }
  },
  persist() {
    const { key, receiverId, note, selected, pending } = this.data;
    if (key) wx.setStorageSync(key, { receiverId, note, selected, pending });
  },
  addDish(id: string) {
    const dish = this.data.dishes.find((row) => row.id === id);
    if (!dish || this.data.selected.some((row) => row.dish_id === dish.id)) return;
    this.setData({ selected: [...this.data.selected, { dish_id: dish.id, quantity: 1, note: '', name: dish.name }] });
    this.persist();
  },
  add(event: WechatMiniprogram.TouchEvent) {
    if (!this.data.pending) this.addDish(String(event.currentTarget.dataset.id));
  },
  remove(event: WechatMiniprogram.TouchEvent) {
    const index = Number(event.currentTarget.dataset.index);
    this.setData({ selected: this.data.selected.filter((_, i) => i !== index) });
    this.persist();
  },
  quantity(event: WechatMiniprogram.Input) {
    this.setData({ [`selected[${Number(event.currentTarget.dataset.index)}].quantity`]: Number(event.detail.value) });
    this.persist();
  },
  itemNote(event: WechatMiniprogram.Input) {
    this.setData({ [`selected[${Number(event.currentTarget.dataset.index)}].note`]: event.detail.value });
    this.persist();
  },
  note(event: WechatMiniprogram.Input) {
    this.setData({ note: event.detail.value });
    this.persist();
  },
  receiver(event: WechatMiniprogram.RadioGroupChange) {
    this.setData({ receiverId: event.detail.value });
    this.persist();
  },
  async send() {
    if (this.data.busy || !this.data.key) return;
    let pending = this.data.pending;
    if (!pending) {
      const { receiverId, selected, note } = this.data;
      if (!this.data.recipients.some((member) => member.id === receiverId) || !selected.length
          || selected.some((item) => !Number.isSafeInteger(item.quantity) || item.quantity < 1)) {
        this.setData({ error: '请选择接收人和菜品，数量须为正整数' });
        return;
      }
      pending = {
        key: Date.now().toString(36) + '-' + Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2),
        payload: { receiver_id: receiverId, note,
          items: selected.map(({ dish_id, quantity, note: itemNote }) => ({ dish_id, quantity, note: itemNote })) }
      };
      this.setData({ pending });
      this.persist();
    }
    this.setData({ busy: true, error: '' });
    try {
      const order = await request<Order>('/orders', 'POST', { ...pending.payload },
        { 'Idempotency-Key': pending.key });
      wx.removeStorageSync(this.data.key);
      wx.redirectTo({ url: '/pages/order/detail?id=' + order.id });
    } catch (error) {
      if (error instanceof RequestError && (error.status === 422
          || ['DISH_UNAVAILABLE', 'RECEIVER_UNAVAILABLE'].includes(error.code || ''))) {
        this.setData({ pending: null });
        this.persist();
      }
      this.setData({ error: (error as Error).message });
    } finally {
      this.setData({ busy: false });
    }
  }
});
