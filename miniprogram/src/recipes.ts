import { imageUrl } from './api';

export interface Dish {
  id: string;
  name: string;
  category: string;
  description: string;
  tags: string[];
  douyin_url: string | null;
  status: 'pending' | 'published' | 'rejected';
  orderable: boolean;
  editable: boolean;
  media_ids: string[];
}

export interface PageResult<T> {
  items: T[];
  total: number;
}

export const dishStatus = { pending: '审核中', published: '已发布', rejected: '审核未通过' };

export async function images(ids: string[]) {
  const urls = await Promise.all(ids.map((id) => imageUrl(id).catch(() => '')));
  return urls.filter(Boolean);
}
