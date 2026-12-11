import config = require('../../config');
import { authHeader, request, RequestError, setSession } from '../../api';
import { refreshBadges } from '../../orders';
import { captureLaunch, consumeLaunch } from '../../launch';

interface Family {
  id: string;
  member_id: string;
  name: string;
}

interface Profile {
  nickname: string;
  family: Family | null;
}

interface Member {
  id: string;
  nickname: string;
  self: boolean;
  initial?: string;
}

interface Invitation {
  invite: string;
  code: string;
}

interface Preview {
  name: string;
  status: 'joined' | 'available' | 'full';
}

function loginCode(): Promise<string> {
  return new Promise((resolve, reject) => {
    wx.login({ success: (result) => resolve(result.code), fail: reject });
  });
}

Page({
  data: {
    local: config.environment === 'local',
    profile: null as Profile | null,
    busy: false,
    error: '',
    agreed: false,
    mode: 'join' as 'join' | 'create',
    familyName: '',
    inviteValue: '',
    orderId: '',
    templateId: '',
    templateError: false,
    invitation: null as Invitation | null,
    inviteImage: '',
    preview: null as Preview | null,
    members: [] as Member[]
  },
  onLoad(options: Record<string, string | undefined>) {
    captureLaunch(options);
    if (!this.data.local) void this.loadTemplate();
  },
  async loadTemplate() {
    this.setData({ templateError: false });
    try {
      const result = await request<{ template_id: string }>('/subscription-template');
      this.setData({ templateId: result.template_id, templateError: false });
    } catch {
      // 模板读取失败时保留重试入口，用户停留期间可再次加载。
      this.setData({ templateError: true });
    }
  },
  onShow() {
    const options = consumeLaunch();
    let scene = '';
    try {
      scene = decodeURIComponent(options.scene || '');
    } catch {
      this.setData({ error: '邀请参数无效' });
    }
    const inviteValue = options.invite || (scene.startsWith('invite_') ? scene.slice(7) : '');
    const orderId = /^[0-9a-f-]{36}$/i.test(options.order || '') ? options.order || '' : '';
    if (inviteValue || orderId) this.setData({ inviteValue, orderId, preview: null });
    if (authHeader().Authorization) void this.run(() => this.refresh());
    else if (!this.data.local) void this.signIn();
    void refreshBadges();
  },
  onShareAppMessage() {
    const invitation = this.data.invitation;
    return invitation
      ? { title: '邀请你加入家庭点菜', path: '/pages/index/index?invite=' + invitation.invite }
      : { title: '家庭点菜', path: '/pages/index/index' };
  },
  async run(action: () => Promise<void>) {
    if (this.data.busy) return;
    this.setData({ busy: true, error: '' });
    try {
      await action();
    } catch (error) {
      if (error instanceof RequestError && error.code === 'SESSION_EXPIRED') {
        setSession('');
        this.setData({ profile: null, members: [], invitation: null, inviteImage: '', preview: null });
      }
      this.setData({ error: error instanceof Error ? error.message : '操作失败，请重试' });
    } finally {
      this.setData({ busy: false });
    }
  },
  async refresh() {
    const profile = await request<Profile>('/me');
    this.setData({ profile });
    if (this.data.orderId) {
      const id = this.data.orderId;
      this.setData({ orderId: '' });
      wx.navigateTo({ url: '/pages/order/detail?id=' + id });
    }
    if (profile.family) {
      const { items } = await request<{ items: Member[] }>('/families/current/members');
      this.setData({ members: items.map((member) => ({ ...member, initial: member.nickname.slice(0, 1) })), preview: null });
      if (this.data.inviteValue) {
        const invite = this.data.inviteValue;
        this.setData({ inviteValue: '' });
        const result = await request<Preview>('/invites/preview', 'POST', { invite });
        if (result.status !== 'joined') this.setData({ error: '请先退出当前家庭，再加入受邀家庭' });
      }
    } else if (this.data.inviteValue) {
      await this.loadPreview();
    }
    this.resumeRedirect();
  },
  resumeRedirect() {
    let target = '';
    try {
      target = wx.getStorageSync('meal.redirect') as string;
    } catch {
      return;
    }
    if (!target || !this.data.profile) return;
    try {
      wx.removeStorageSync('meal.redirect');
    } catch {
      // 即使清理失败也继续尝试回到原页面。
    }
    wx.navigateTo({ url: target, fail: () => { wx.redirectTo({ url: target }); } });
  },
  inbox() {
    wx.switchTab({ url: '/pages/inbox/inbox' });
  },
  setMode(event: WechatMiniprogram.TouchEvent) {
    const mode = event.currentTarget.dataset.mode;
    if (mode === 'join' || mode === 'create') this.setData({ mode });
  },
  subscribe() {
    const templateId = this.data.templateId;
    if (!templateId) return;
    wx.requestSubscribeMessage({
      tmplIds: [templateId],
      success: (result) => wx.showToast({
        title: result[templateId] === 'accept' ? '已允许提醒' : '仍可在站内查看点单', icon: 'none'
      }),
      fail: () => wx.showToast({ title: '仍可在站内查看点单', icon: 'none' })
    });
  },
  toggleAgree() {
    this.setData({ agreed: !this.data.agreed });
  },
  async signIn(event?: WechatMiniprogram.TouchEvent) {
    if (!this.data.agreed) {
      this.setData({ error: '请先阅读并同意《用户协议》和《隐私政策》' });
      return;
    }
    await this.run(async () => {
      if (wx.requirePrivacyAuthorize) {
        // 微信隐私授权：未同意时系统会弹出官方隐私提示，失败不阻断登录。
        wx.requirePrivacyAuthorize({});
      }
      const code = this.data.local ? String(event?.currentTarget.dataset.code || '') : await loginCode();
      const result = await request<{ token: string }>('/auth/login', 'POST', { code });
      setSession(result.token);
      this.setData({ profile: null, members: [], invitation: null, inviteImage: '', preview: null });
      await this.refresh();
    });
  },
  updateName(event: WechatMiniprogram.Input) {
    this.setData({ familyName: event.detail.value });
  },
  updateInvite(event: WechatMiniprogram.Input) {
    this.setData({ inviteValue: event.detail.value, preview: null });
  },
  async createFamily() {
    await this.run(async () => {
      await request('/families', 'POST', { name: this.data.familyName });
      this.setData({ familyName: '', inviteValue: '' });
      await this.refresh();
    });
  },
  async loadPreview() {
    const preview = await request<Preview>('/invites/preview', 'POST', { invite: this.data.inviteValue });
    this.setData({ preview });
  },
  async previewInvite() {
    await this.run(() => this.loadPreview());
  },
  async joinFamily() {
    await this.run(async () => {
      await request('/families/join', 'POST', { invite: this.data.inviteValue });
      this.setData({ inviteValue: '', preview: null });
      await this.refresh();
    });
  },
  async createInvitation() {
    await this.run(async () => {
      const invitation = await request<Invitation>('/families/current/invites', 'POST');
      this.setData({ invitation, inviteImage: '' });
    });
  },
  async showCode() {
    await this.run(async () => {
      const invitation = this.data.invitation;
      if (!invitation) return;
      const code = await request<{ content: string; media_type: string }>(
        '/families/current/invites/' + invitation.invite + '/code'
      );
      if (code.media_type === 'image/svg+xml') {
        wx.showToast({ title: '本地 Mock 已生成', icon: 'none' });
        return;
      }
      const extension = code.media_type === 'image/jpeg' ? 'jpg' : 'png';
      const path = wx.env.USER_DATA_PATH + '/family-invite.' + extension;
      wx.getFileSystemManager().writeFileSync(path, code.content, 'base64');
      this.setData({ inviteImage: path });
    });
  },
  copyCode() {
    if (this.data.invitation) wx.setClipboardData({ data: this.data.invitation.code });
  },
  switchAccount() {
    setSession('');
    this.setData({ profile: null, members: [], invitation: null, inviteImage: '', preview: null, error: '' });
  },
  confirmLeave() {
    wx.showModal({
      title: '退出家庭',
      content: '退出后将无法访问该家庭的数据。最后一位成员退出时家庭会解散。',
      success: (result) => {
        if (result.confirm) void this.leave();
      }
    });
  },
  async leave() {
    await this.run(async () => {
      const family = this.data.profile?.family;
      await request('/families/current/leave', 'POST');
      if (family) wx.removeStorageSync('meal.draft.' + family.id + '.' + family.member_id);
      this.setData({ members: [], invitation: null, inviteImage: '', inviteValue: '', preview: null });
      await this.refresh();
    });
  }
});
