import { imageUrl } from './api';

export interface Dish {
  id: string;
  name: string;
  category: string;
  description: string;
  tags: string[];
  douyin_url: string | null;
  status: 'pending' | 'published' | 'rejected';
  review_reason?: string | null;
  orderable: boolean;
  editable: boolean;
  media_ids: string[];
  missing_media?: number;
}

export interface PageResult<T> {
  items: T[];
  total: number;
}

export const dishStatus = { pending: '审核中', published: '已发布', rejected: '审核未通过' };

const IMAGE_CONCURRENCY = 4;

async function mapLimit<T, R>(items: T[], limit: number, mapper: (item: T) => Promise<R>): Promise<R[]> {
  const results = new Array<R>(items.length);
  let cursor = 0;
  const worker = async () => {
    while (cursor < items.length) {
      const index = cursor++;
      results[index] = await mapper(items[index]);
    }
  };
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, () => worker()));
  return results;
}

/** 去重 media_id 并限制并发签名，返回 id 到地址的映射；单张失败不影响其它图片。 */
export async function imageMap(ids: string[]): Promise<Record<string, string>> {
  const unique = Array.from(new Set(ids.filter(Boolean)));
  const urls = await mapLimit(unique, IMAGE_CONCURRENCY, (id) => imageUrl(id).catch(() => ''));
  const map: Record<string, string> = {};
  unique.forEach((id, index) => { if (urls[index]) map[id] = urls[index]; });
  return map;
}

export async function images(ids: string[]) {
  const map = await imageMap(ids);
  return ids.map((id) => map[id]).filter((url): url is string => Boolean(url));
}
