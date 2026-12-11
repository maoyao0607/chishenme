import { request } from '../../api';
import { Dish, dishStatus, images } from '../../recipes';

Page({
  data: { id: '', dish: null as Dish | null, urls: [] as string[], status: '', reviewReason: '', error: '' },
  onLoad(options: Record<string, string | undefined>) {
    this.setData({ id: options.id || '' });
  },
  onShow() {
    void this.load();
  },
  async load() {
    try {
      const dish = await request<Dish>('/dishes/' + this.data.id);
      this.setData({ dish, status: dishStatus[dish.status], reviewReason: dish.review_reason || '',
        urls: await images(dish.media_ids), error: '' });
    } catch (error) {
      this.setData({ dish: null, urls: [], error: (error as Error).message });
    }
  },
  goBack() {
    wx.navigateBack({ fail: () => { wx.switchTab({ url: '/pages/home/home' }); } });
  },
  goEdit() {
    if (this.data.dish?.editable) wx.navigateTo({ url: '/pages/dish/edit?id=' + this.data.id });
  },
  goOrder() {
    wx.navigateTo({ url: '/pages/order/create' });
  },
  addToOrder() {
    wx.navigateTo({ url: '/pages/order/create?dish=' + this.data.id });
  },
  copy() {
    const url = this.data.dish?.douyin_url;
    if (url) wx.setClipboardData({ data: url });
  },
  remove() {
    wx.showModal({
      title: '删除菜品',
      content: '删除后菜品将从家庭菜谱移除。',
      success: async (result) => {
        if (!result.confirm) return;
        try {
          await request('/dishes/' + this.data.id, 'DELETE');
          wx.navigateBack();
        } catch (error) {
          this.setData({ error: (error as Error).message });
        }
      }
    });
  }
});
