import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';
import { MemoryRouter } from 'react-router-dom';
import BookReviews from '../components/BookReviews';
import { bookService } from '../services/bookService';
import { useAuth } from '../context/AuthContext';

jest.mock('../services/bookService', () => ({
  bookService: { reviews: jest.fn(), addReview: jest.fn(), addReply: jest.fn() },
}));
jest.mock('../context/AuthContext', () => ({ useAuth: jest.fn() }));

const sample = { data: {
  stats: { bookId: 4, averageRating: 4, reviewCount: 6, totalReplies: 9 },
  reviews: [{ id: 'hw9-01', bookId: 4, reviewer: '小林', rating: 5, text: '手心出汗。',
    replies: [{ reviewer: '阿青', text: '我也反复读了好几次。' }] }],
} };

beforeEach(() => jest.resetAllMocks());

function renderReviews(username) {
  useAuth.mockReturnValue({ user: username ? { username } : null, isAuthenticated: !!username });
  render(<MemoryRouter><BookReviews bookId={4} /></MemoryRouter>);
}

test('未登录可看均分、总数和嵌套回复，但不能评价', async () => {
  bookService.reviews.mockResolvedValue(sample);
  renderReviews();
  expect(await screen.findByText('4.0')).toBeInTheDocument();
  expect(screen.getByText('6 条评价，9 条回复')).toBeInTheDocument();
  expect(screen.getByText(/我也反复读了好几次/)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: '登录' })).toHaveAttribute('href', '/login');
  expect(screen.queryByRole('button', { name: /回\s*复/ })).not.toBeInTheDocument();
});

test('登录后可以回复，成功后重新读取统计', async () => {
  bookService.reviews.mockResolvedValue(sample);
  bookService.addReply.mockResolvedValue({});
  renderReviews('bob');
  fireEvent.click(await screen.findByRole('button', { name: /回\s*复/ }));
  fireEvent.change(screen.getByLabelText('回复内容'), { target: { value: '同感' } });
  fireEvent.click(screen.getByRole('button', { name: /发\s*送/ }));
  await waitFor(() => expect(bookService.reviews).toHaveBeenCalledTimes(2));
  expect(bookService.addReply).toHaveBeenCalledWith(4, 'hw9-01', '同感');
});

test('已评价的用户不再显示评价表单', async () => {
  bookService.reviews.mockResolvedValue(sample);
  renderReviews('小林');
  expect(await screen.findByText('你已经评价过这本书')).toBeInTheDocument();
  expect(screen.queryByLabelText('评价内容')).not.toBeInTheDocument();
});

test('加载失败可以重试', async () => {
  bookService.reviews.mockRejectedValueOnce(new Error('暂时不可用')).mockResolvedValue(sample);
  renderReviews();
  expect(await screen.findByText('暂时不可用')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: /重\s*试/ }));
  expect(await screen.findByText('4.0')).toBeInTheDocument();
});
