import { request } from '../../api';
import { Dish, dishStatus, images, PageResult } from '../../recipes';

type Card = Dish & { cover: string; label: string };

Page({
  data: { dishes: [] as Card[], search: '', category: '', error: '', page: 1, total: 0 },
  onShow() {
    void this.load(1);
  },
  onReachBottom() {
    if (this.data.dishes.length < this.data.total) void this.load(this.data.page + 1);
  },
  async load(page: number) {
    try {
      const { items, total } = await request<PageResult<Dish>>('/dishes', 'GET', {
        page, search: this.data.search, ...(this.data.category ? { category: this.data.category } : {})
      });
      const cards = await Promise.all(items.map(async (dish) => ({
        ...dish, label: dishStatus[dish.status], cover: (await images(dish.media_ids.slice(0, 1)))[0] || ''
      })));
      this.setData({ dishes: page === 1 ? cards : [...this.data.dishes, ...cards], error: '', page, total });
    } catch (error) {
      this.setData({ dishes: [], error: (error as Error).message, total: 0 });
    }
  },
  search(event: WechatMiniprogram.Input) {
    this.setData({ search: event.detail.value });
    void this.load(1);
  },
  filter(event: WechatMiniprogram.Input) {
    this.setData({ category: event.detail.value.trim() });
    void this.load(1);
  }
});
