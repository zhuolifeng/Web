import { http } from './http';

/**
 * 书籍服务：封装所有书籍相关的 API 调用。
 * 普通用户可浏览和搜索，管理员可增删改。
 */
export const bookService = {
  list:     (keyword) => http.get('/books' + (keyword ? `?keyword=${encodeURIComponent(keyword)}` : '')),
  recommendations: () => http.get('/recommend/books'),
  semanticSearch: (params) => http.get('/books/semantic-search?' + new URLSearchParams(params)),
  getById:  (id)      => http.get(`/book/${id}`),
  // 图书评价（hw9，MongoDB）
  reviews:   (id)       => http.get(`/book/${id}/reviews`),
  addReview: (id, data) => http.post(`/book/${id}/reviews`, data),
  addReply:  (id, reviewId, text) =>
    http.post(`/book/${id}/reviews/${encodeURIComponent(reviewId)}/replies`, { text }),
  // 管理员操作
  create:   (data)    => http.post('/admin/books', data),
  update:   (id, data)=> http.put(`/admin/books/${id}`, data),
  remove:   (id)      => http.del(`/admin/books/${id}`),
};

export default bookService;
