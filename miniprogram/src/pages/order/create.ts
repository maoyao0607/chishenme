import { request, RequestError } from '../../api';
import { Order } from '../../orders';
import { Dish, PageResult } from '../../recipes';

interface Recipient { id: string; nickname: string; self: boolean; initial?: string }
interface Item { dish_id: string; quantity: number; note: string; name: string; invalid?: boolean }
interface Payload { receiver_id: string; title: string; note: string; items: Omit<Item, 'name' | 'invalid'>[] }
interface Pending { key: string; payload: Payload }
interface Draft { receiverId: string; title: string; note: string; selected: Item[]; pending: Pending | null }

function newKey(): string {
  return Date.now().toString(36) + '-' + Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
}

Page({
  data: {
    key: '', dishId: '', title: '', dishes: [] as Dish[], dishSearch: '',
    dishPage: 1, dishTotal: 0, dishesLoading: false,
    recipients: [] as Recipient[],
    selected: [] as Item[], receiverId: '', note: '', pending: null as Pending | null,
    totalQty: 0, receiverName: '', pickerOpen: false,
    busy: true, submitted: false, error: ''
  },
  async onLoad(options: Record<string, string | undefined>) {
    try {
      const profile = await request<{family: {id: string; member_id: string} | null}>('/me');
      if (!profile.family) throw new Error('请先加入家庭');
      const key = 'meal.draft.' + profile.family.id + '.' + profile.family.member_id;
      const saved = wx.getStorageSync(key) as Draft | undefined;
      this.setData({ key, dishId: options.dish || '', title: saved?.title || '',
        selected: saved?.selected || [], receiverId: saved?.receiverId || '',
        note: saved?.note || '', pending: saved?.pending || null });
      const [members] = await Promise.all([
        request<{ items: { id: string; nickname: string; self: boolean }[] }>('/families/current/members'),
        this.loadDishes(1)
      ]);
      const recipients: Recipient[] = members.items
        .filter((member) => !member.self)
        .map((member) => ({ ...member, initial: member.nickname.slice(0, 1) }));
      // 接收人退组后从选项消失；保留草稿但要求重选，而不是沿用失效的 id。
      let receiverId = this.data.receiverId;
      let error = this.data.error;
      if (receiverId && !recipients.some((member) => member.id === receiverId)) {
        receiverId = '';
        error = '接收人已离开家庭，请重新选择';
      }
      this.setData({ recipients, receiverId, error });
      this.persist();
      if (this.data.dishId && !this.data.pending) void this.addDish(this.data.dishId);
    } catch (error) {
      this.setData({ error: (error as Error).message });
    } finally {
      this.setData({ busy: false });
    }
  },
  async loadDishes(page: number) {
    if (this.data.dishesLoading) return;
    this.setData({ dishesLoading: true });
    const search = this.data.dishSearch.trim();
    try {
      const result = await request<PageResult<Dish>>('/dishes', 'GET', {
        page, page_size: 30, ...(search ? { search } : {})
      });
      const items = result.items.filter((dish) => dish.orderable);
      const dishes = page === 1 ? items : [...this.data.dishes, ...items];
      this.setData({ dishes, dishPage: page, dishTotal: result.total });
    } catch (error) {
      this.setData({ error: (error as Error).message });
    } finally {
      this.setData({ dishesLoading: false });
    }
  },
  searchDish(event: WechatMiniprogram.Input) {
    this.setData({ dishSearch: event.detail.value });
    void this.loadDishes(1);
  },
  moreDishes() {
    if (this.data.dishes.length < this.data.dishTotal) void this.loadDishes(this.data.dishPage + 1);
  },
  togglePicker() {
    this.setData({ pickerOpen: !this.data.pickerOpen });
  },
  goBack() {
    wx.navigateBack({ fail: () => { wx.switchTab({ url: '/pages/home/home' }); } });
  },
  persist() {
    const { key, receiverId, title, note, selected, pending } = this.data;
    if (!key) return;
    const totalQty = selected.reduce((sum, item) => sum + (Number(item.quantity) || 0), 0);
    const receiver = this.data.recipients.find((member) => member.id === receiverId);
    this.setData({ totalQty, receiverName: receiver ? receiver.nickname : '' });
    try {
      wx.setStorageSync(key, { receiverId, title, note, selected, pending });
    } catch {
      // 草稿写入失败不等于提交失败，提示后仍允许本次发送。
      this.setData({ error: '草稿保存失败，请保持页面打开后重试' });
    }
  },
  async addDish(id: string) {
    let dish = this.data.dishes.find((row) => row.id === id);
    if (!dish) {
      try {
        dish = await request<Dish>('/dishes/' + id);
      } catch {
        this.setData({ error: '菜品不可用，请重新选择' });
        return;
      }
    }
    if (!dish.orderable || this.data.selected.some((row) => row.dish_id === dish!.id)) return;
    this.setData({ selected: [...this.data.selected, { dish_id: dish.id, quantity: 1, note: '', name: dish.name }] });
    this.persist();
  },
  add(event: WechatMiniprogram.TouchEvent) {
    if (!this.data.pending) void this.addDish(String(event.currentTarget.dataset.id));
  },
  remove(event: WechatMiniprogram.TouchEvent) {
    const index = Number(event.currentTarget.dataset.index);
    this.setData({ selected: this.data.selected.filter((_, i) => i !== index) });
    this.persist();
  },
  step(event: WechatMiniprogram.TouchEvent) {
    const index = Number(event.currentTarget.dataset.index);
    const delta = Number(event.currentTarget.dataset.delta);
    const quantity = this.data.selected[index].quantity + delta;
    if (quantity < 1 || quantity > 99) return;
    this.setData({ [`selected[${index}].quantity`]: quantity });
    this.persist();
  },
  itemNote(event: WechatMiniprogram.Input) {
    this.setData({ [`selected[${Number(event.currentTarget.dataset.index)}].note`]: event.detail.value });
    this.persist();
  },
  title(event: WechatMiniprogram.Input) {
    this.setData({ title: event.detail.value });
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
  pickReceiver(event: WechatMiniprogram.TouchEvent) {
    if (this.data.busy || this.data.pending) return;
    this.setData({ receiverId: String(event.currentTarget.dataset.id) });
    this.persist();
  },
  async send() {
    if (this.data.busy || this.data.submitted || !this.data.key) return;
    let pending = this.data.pending;
    if (!pending) {
      const { receiverId, title, selected, note } = this.data;
      if (!this.data.recipients.some((member) => member.id === receiverId) || !selected.length
          || selected.some((item) => item.invalid)
          || selected.some((item) => !Number.isSafeInteger(item.quantity) || item.quantity < 1)) {
        this.setData({ error: '请选择有效接收人和菜品，数量须为正整数' });
        return;
      }
      pending = {
        key: newKey(),
        payload: { receiver_id: receiverId, title: title.trim(), note,
          items: selected.map(({ dish_id, quantity, note: itemNote }) => ({ dish_id, quantity, note: itemNote })) }
      };
      this.setData({ pending });
      this.persist();
    }
    this.setData({ busy: true, error: '' });
    try {
      const order = await request<Order>('/orders', 'POST', { ...pending.payload },
        { 'Idempotency-Key': pending.key });
      // 成功即锁定，避免跳转前的重复点击再次提交。
      this.setData({ submitted: true, pending: null });
      try { wx.removeStorageSync(this.data.key); } catch { /* 清理失败不影响已成功的提交 */ }
      wx.redirectTo({ url: '/pages/order/detail?id=' + order.id });
    } catch (error) {
      this.setData({ busy: false });
      if (error instanceof RequestError && (error.status === 422
          || ['DISH_UNAVAILABLE', 'RECEIVER_UNAVAILABLE'].includes(error.code || ''))) {
        // 提交内容已失效，需要重新选择后才能再发；但不清空已选草稿。
        this.setData({ pending: null });
        this.persist();
        void this.loadDishes(1);
      }
      this.setData({ error: (error as Error).message });
      return;
    }
    this.setData({ busy: false });
  }
});
