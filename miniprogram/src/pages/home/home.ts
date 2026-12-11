import { request } from '../../api';
import { Dish, dishStatus, imageMap, PageResult } from '../../recipes';

type Card = Dish & { cover: string; label: string };

Page({
  data: {
    dishes: [] as Card[], search: '', category: '', error: '',
    categories: ['全部', '荤菜', '素菜', '汤', '主食', '其他'], categoryIndex: 0,
    page: 1, total: 0, loading: false, seq: 0
  },
  onShow() {
    void this.load(1);
  },
  onPullDownRefresh() {
    void this.load(1).finally(() => wx.stopPullDownRefresh());
  },
  onReachBottom() {
    if (!this.data.loading && this.data.dishes.length < this.data.total) void this.load(this.data.page + 1);
  },
  async load(page: number) {
    const seq = this.data.seq + 1;
    const first = page === 1;
    this.setData({ seq, ...(first ? { loading: true } : {}) });
    try {
      const { items, total } = await request<PageResult<Dish>>('/dishes', 'GET', {
        page, search: this.data.search, ...(this.data.category ? { category: this.data.category } : {})
      });
      if (this.data.seq !== seq) return;
      const cards = items.map((dish) => ({ ...dish, label: dishStatus[dish.status], cover: '' }));
      if (first) {
        this.setData({ dishes: cards, error: '', page, total, loading: false });
      } else {
        // 翻页按 id 去重，避免同一页被重复追加。
        const seen = new Set(this.data.dishes.map((card) => card.id));
        const merged = [...this.data.dishes, ...cards.filter((card) => !seen.has(card.id))];
        this.setData({ dishes: merged, error: '', page, total, loading: false });
      }
      void this.loadCovers(items);
    } catch (error) {
      if (this.data.seq !== seq) return;
      // 旧请求失败不得清空新列表；仅首屏失败才重置列表。
      if (first) {
        this.setData({ dishes: [], error: (error as Error).message, total: 0, page: 1, loading: false });
      } else {
        this.setData({ error: (error as Error).message, loading: false });
      }
    }
  },
  async loadCovers(items: Dish[]) {
    const ids = items.filter((dish) => dish.media_ids.length).map((dish) => dish.media_ids[0]);
    if (!ids.length) return;
    try {
      const covers = await imageMap(ids);
      this.setData({
        dishes: this.data.dishes.map((card) => {
          const dish = items.find((entry) => entry.id === card.id);
          if (!dish || !dish.media_ids.length) return card;
          const cover = covers[dish.media_ids[0]] || '';
          return cover ? { ...card, cover } : card;
        })
      });
    } catch {
      // 封面为增强信息，失败不影响菜谱文字与入口
    }
  },
  search(event: WechatMiniprogram.Input) {
    this.setData({ search: event.detail.value });
    void this.load(1);
  },
  filter(event: WechatMiniprogram.PickerChange) {
    const index = Number(event.detail.value);
    const category = index > 0 ? this.data.categories[index] : '';
    this.setData({ category, categoryIndex: index });
    void this.load(1);
  }
});
