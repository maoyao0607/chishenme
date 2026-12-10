import config = require('./config');

interface ApiError {
  error?: { code: string; message: string };
}

export class RequestError extends Error {
  constructor(message: string, readonly status: number, readonly code?: string) {
    super(message);
  }
}

const sessionKey = 'meal.session';

export function setSession(token: string) {
  if (token) wx.setStorageSync(sessionKey, token);
  else wx.removeStorageSync(sessionKey);
}

export function authHeader(): Record<string, string> {
  const token = wx.getStorageSync(sessionKey);
  return token ? { Authorization: 'Bearer ' + token } : {};
}

export function request<T extends WechatMiniprogram.IAnyObject>(
  path: string,
  method: 'GET' | 'POST' | 'PUT' | 'DELETE' = 'GET',
  data?: Record<string, unknown>,
  headers: Record<string, string> = {}
): Promise<T> {
  return new Promise((resolve, reject) => {
    wx.request<T | ApiError>({
      url: config.apiBaseUrl + '/api/v1' + path,
      method,
      data,
      header: { ...authHeader(), ...headers },
      timeout: 6000,
      success(response) {
        if (response.statusCode >= 200 && response.statusCode < 300) {
          resolve(response.data as T);
          return;
        }
        const error = response.data as ApiError | null;
        reject(new RequestError(
          error?.error?.message || `HTTP ${response.statusCode}`,
          response.statusCode,
          error?.error?.code
        ));
      },
      fail() {
        reject(new Error('无法连接 API，请检查服务地址和网络'));
      }
    });
  });
}

export async function imageUrl(id: string): Promise<string> {
  return (await request<{ url: string }>('/media/' + id)).url;
}

export function uploadImage(filePath: string): Promise<{ id: string }> {
  return new Promise((resolve, reject) => {
    wx.uploadFile({
      url: config.apiBaseUrl + '/api/v1/media',
      name: 'file',
      filePath,
      header: authHeader(),
      success(result) {
        try {
          const response = JSON.parse(result.data);
          if (result.statusCode === 201 && typeof response.id === 'string') {
            resolve(response);
            return;
          }
          reject(new RequestError(response.error?.message || '图片上传失败',
            result.statusCode, response.error?.code));
        } catch {
          reject(new Error('图片上传失败'));
        }
      },
      fail: () => reject(new Error('图片上传失败，请检查网络'))
    });
  });
}
