import { request, uploadImage } from '../../api';
import { Dish, dishStatus, images } from '../../recipes';

Page({
  data: {
    id: '', name: '', category: '', description: '', douyin_url: '', tagsInput: '',
    media_ids: [] as string[], urls: [] as string[], status: '', busy: false, error: ''
  },
  async onLoad(options: Record<string, string | undefined>) {
    if (!options.id) return;
    this.setData({ id: options.id, busy: true });
    try {
      const dish = await request<Dish>('/dishes/' + options.id, 'GET', { draft: true });
      this.setData({ name: dish.name, category: dish.category, description: dish.description,
        douyin_url: dish.douyin_url || '', tagsInput: dish.tags.join('、'),
        media_ids: dish.media_ids, status: dishStatus[dish.status],
        urls: await Promise.all(dish.media_ids.map(async (id) => (await images([id]))[0] || '')) });
    } catch (error) {
      this.setData({ error: (error as Error).message });
    } finally {
      this.setData({ busy: false });
    }
  },
  input(event: WechatMiniprogram.Input) {
    const field: string = event.currentTarget.dataset.field;
    if (['name', 'category', 'description', 'douyin_url', 'tagsInput'].includes(field)) {
      this.setData({ [field]: event.detail.value });
    }
  },
  choose() {
    if (this.data.busy || this.data.media_ids.length >= 9) return;
    wx.chooseMedia({
      mediaType: ['image'], sizeType: ['compressed'], count: 9 - this.data.media_ids.length,
      success: (result) => {
        if (result.tempFiles.some((file) => file.size > 5 * 1024 * 1024)) {
          this.setData({ error: '单张图片不得超过 5 MB' });
          return;
        }
        void this.upload(result.tempFiles.map((file) => file.tempFilePath));
      }
    });
  },
  async upload(paths: string[]) {
    this.setData({ busy: true, error: '' });
    try {
      for (const path of paths) {
        const media = await uploadImage(path);
        this.setData({ media_ids: [...this.data.media_ids, media.id], urls: [...this.data.urls, path] });
      }
    } catch (error) {
      this.setData({ error: (error as Error).message });
    } finally {
      this.setData({ busy: false });
    }
  },
  remove(event: WechatMiniprogram.TouchEvent) {
    const index = Number(event.currentTarget.dataset.index);
    this.setData({
      media_ids: this.data.media_ids.filter((_, position) => position !== index),
      urls: this.data.urls.filter((_, position) => position !== index)
    });
  },
  async save() {
    if (this.data.busy) return;
    const { id, name, category, description, douyin_url, media_ids, tagsInput } = this.data;
    const tags = Array.from(new Set(tagsInput.split(/[，,、]/).map((tag) => tag.trim()).filter(Boolean)));
    if (tags.length > 10 || tags.some((tag) => tag.length > 16)) {
      this.setData({ error: '最多添加 10 个标签，每个标签不超过 16 个字符' });
      return;
    }
    this.setData({ busy: true, error: '' });
    try {
      await request(id ? '/dishes/' + id : '/dishes', id ? 'PUT' : 'POST',
        { name, category, description, douyin_url, media_ids, tags });
      wx.showToast({ title: '已提交审核', icon: 'none' });
      wx.navigateBack();
    } catch (error) {
      this.setData({ error: (error as Error).message });
    } finally {
      this.setData({ busy: false });
    }
  }
});
