import { request } from './api';
import { PageResult } from './recipes';

export type OrderState = 'sent' | 'accepted' | 'rejected' | 'cancelled';
export type Role = 'received' | 'initiated';

export interface Order {
  id: string;
  title: string;
  state: OrderState;
  role: Role;
  items: { dish_id: string; name: string; quantity: number; note: string; media_ids: string[] }[];
  note: string;
  created_at: string;
  viewed_at: string | null;
  sender_name?: string;
  receiver_name?: string;
}

export interface NoticeOrder {
  title: string;
  count: number;
  state: OrderState;
  other_name: string;
  created_at: string;
}

export interface Notice {
  id: string;
  order_id: string;
  kind: OrderState;
  read_at: string | null;
  created_at: string;
  order: NoticeOrder | null;
}

export interface Inbox extends PageResult<Notice> {
  pending: number;
  unread: number;
}

export const orderStatus = { sent: '待处理', accepted: '已接受', rejected: '已拒绝', cancelled: '已取消' };
export const eventText = { sent: '发送了点单', accepted: '接受了点单', rejected: '拒绝了点单', cancelled: '取消了点单' };

export function shortTime(value: string) {
  return value ? value.replace('T', ' ').slice(0, 16) : '';
}

export async function refreshBadges() {
  const result = await request<Inbox>('/notifications', 'GET', { page_size: 1 }).catch(() => null);
  if (result?.pending) wx.showTabBarRedDot({ index: 1 });
  else wx.hideTabBarRedDot({ index: 1 });
  if (result?.unread) wx.showTabBarRedDot({ index: 2 });
  else wx.hideTabBarRedDot({ index: 2 });
  return result;
}
