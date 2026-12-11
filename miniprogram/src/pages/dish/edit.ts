import { request, RequestError, uploadImage } from '../../api';
import { Dish, dishStatus, imageMap } from '../../recipes';

function newKey(): string {
  return Date.now().toString(36) + '-' + Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
}

Page({
  data: {
    id: '', name: '', category: '', description: '', douyin_url: '', tagsInput: '',
    categories: ['荤菜', '素菜', '汤', '主食', '其他'] as string[],
    categoryLabels: ['荤菜', '素菜', '汤羹', '主食', '其他'] as string[],
    categoryIndex: -1, tagsList: [] as string[],
    media_ids: [] as string[], urls: [] as string[], status: '', reviewReason: '',
    missingMedia: 0, imagesReady: false, createKey: '',
    loaded: true, loadFailed: false, busy: false, error: ''
  },
  goBack() {
    wx.navigateBack({ fail: () => { wx.switchTab({ url: '/pages/home/home' }); } });
  },
  async onLoad(options: Record<string, string | undefined>) {
    if (!options.id) return;
    this.setData({ id: options.id, loaded: false });
    await this.load();
  },
  async load() {
    if (!this.data.id) return;
    this.setData({ busy: true, loadFailed: false, error: '', imagesReady: false });
    try {
      const dish = await request<Dish>('/dishes/' + this.data.id, 'GET', { draft: true });
      this.setData({
        name: dish.name, category: dish.category, description: dish.description,
        categoryIndex: this.data.categories.indexOf(dish.category),
        douyin_url: dish.douyin_url || '', tagsInput: dish.tags.join('、'),
        tagsList: dish.tags,
        media_ids: dish.media_ids, status: dishStatus[dish.status],
        reviewReason: dish.review_reason || '', missingMedia: dish.missing_media || 0,
        urls: [], loaded: true
      });
      void this.loadImages(dish.media_ids);
    } catch (error) {
      // 保留上一次成功加载的字段，避免用空表单覆盖原菜品。
      this.setData({ loadFailed: true, loaded: false, error: (error as Error).message });
    } finally {
      this.setData({ busy: false });
    }
  },
  async loadImages(ids: string[]) {
    if (ids.join(',') !== this.data.media_ids.join(',')) return;
    if (!ids.length) {
      this.setData({ urls: [], imagesReady: true });
      return;
    }
    try {
      const map = await imageMap(ids);
      if (ids.join(',') !== this.data.media_ids.join(',')) return;
      this.setData({ urls: ids.map((id) => map[id] || ''), imagesReady: true });
    } catch {
      // 图片为增强信息，签名失败不影响文字字段和保存。
      if (ids.join(',') !== this.data.media_ids.join(',')) return;
      this.setData({ urls: ids.map(() => ''), imagesReady: true });
    }
  },
  async retry() {
    if (this.data.busy) return;
    await this.load();
  },
  input(event: WechatMiniprogram.Input) {
    const field: string = event.currentTarget.dataset.field;
    if (['name', 'category', 'description', 'douyin_url', 'tagsInput'].includes(field)) {
      const patch: Record<string, unknown> = { [field]: event.detail.value, ...(this.data.id ? {} : { createKey: '' }) };
      if (field === 'tagsInput') {
        patch.tagsList = Array.from(new Set(String(event.detail.value).split(/[，,、]/).map((tag) => tag.trim()).filter(Boolean)));
      }
      // 内容变了就不再沿用既有幂等键，下一次保存视为新的提交。
      this.setData(patch);
    }
  },
  removeTag(event: WechatMiniprogram.TouchEvent) {
    const index = Number(event.currentTarget.dataset.index);
    const tagsList = this.data.tagsList.filter((_, position) => position !== index);
    this.setData({ tagsList, tagsInput: tagsList.join('、'), ...(this.data.id ? {} : { createKey: '' }) });
  },
  pickCategory(event: WechatMiniprogram.PickerChange) {
    const index = Number(event.detail.value);
    this.setData({
      categoryIndex: index, category: this.data.categories[index] || '',
      ...(this.data.id ? {} : { createKey: '' })
    });
  },
  tapCategory(event: WechatMiniprogram.TouchEvent) {
    if (!this.data.loaded || this.data.busy) return;
    const index = Number(event.currentTarget.dataset.index);
    this.setData({
      categoryIndex: index, category: this.data.categories[index] || '',
      ...(this.data.id ? {} : { createKey: '' })
    });
  },
  choose() {
    if (!this.data.loaded || this.data.busy || this.data.media_ids.length >= 9) return;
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
    if (!this.data.loaded) return;
    const index = Number(event.currentTarget.dataset.index);
    this.setData({
      media_ids: this.data.media_ids.filter((_, position) => position !== index),
      urls: this.data.urls.filter((_, position) => position !== index)
    });
  },
  clearMissing() {
    this.setData({ missingMedia: 0, error: '' });
  },
  async save() {
    if (this.data.busy) return;
    if (this.data.id && (!this.data.loaded || this.data.loadFailed)) {
      this.setData({ error: '原菜品尚未加载成功，请先重试加载，避免覆盖已有内容' });
      return;
    }
    if (this.data.id && !this.data.imagesReady) {
      this.setData({ error: '图片尚未加载完成，请稍候再提交' });
      return;
    }
    if (this.data.missingMedia > 0) {
      this.setData({ error: '有 ' + this.data.missingMedia + ' 张图片已失效，请先点击“移除失效图片”再保存' });
      return;
    }
    const { id, name, category, description, douyin_url, media_ids, tagsInput } = this.data;
    if (!this.data.categories.includes(category)) {
      this.setData({ error: '请选择分类' });
      return;
    }
    const tags = Array.from(new Set(tagsInput.split(/[，,、]/).map((tag) => tag.trim()).filter(Boolean)));
    if (tags.length > 10 || tags.some((tag) => tag.length > 16)) {
      this.setData({ error: '最多添加 10 个标签，每个标签不超过 16 个字符' });
      return;
    }
    this.setData({ busy: true, error: '' });
    try {
      let createKey = this.data.createKey;
      if (!id && !createKey) {
        createKey = newKey();
        this.setData({ createKey });
      }
      await request(id ? '/dishes/' + id : '/dishes', id ? 'PUT' : 'POST',
        { name, category, description, douyin_url, media_ids, tags },
        id ? {} : { 'Idempotency-Key': createKey });
      this.setData({ createKey: '' });
      wx.showToast({ title: '已提交审核', icon: 'none' });
      wx.navigateBack();
    } catch (error) {
      if (error instanceof RequestError && error.code === 'IDEMPOTENCY_CONFLICT') {
        this.setData({ createKey: '' });
        this.setData({ error: '内容已变化，请重新提交' });
      } else {
        this.setData({ error: (error as Error).message });
      }
    } finally {
      this.setData({ busy: false });
    }
  }
});
