import { render, screen, fireEvent } from '@testing-library/react';
import '@testing-library/jest-dom';
import { MemoryRouter } from 'react-router-dom';
import RecommendationsPage from '../pages/RecommendationsPage';
import { bookService } from '../services/bookService';

jest.mock('../services/bookService', () => ({ bookService: { recommendations: jest.fn() } }));

function renderPage() {
  render(<MemoryRouter><RecommendationsPage /></MemoryRouter>);
}

test('按接口顺序显示书名和购买人数，并链接至对应书号', async () => {
  bookService.recommendations.mockResolvedValueOnce({ data: [
    { bookId: 4, title: '三体（全集）', friendCount: 4 },
    { bookId: 3, title: '活着', friendCount: 3 },
  ] });
  renderPage();
  const links = await screen.findAllByRole('link');
  expect(links[0]).toHaveTextContent('三体（全集）');
  expect(links[0]).toHaveTextContent('4 位好友买过');
  expect(links[0]).toHaveAttribute('href', '/book/4');
  expect(links[1]).toHaveAttribute('href', '/book/3');
});

test('加载失败可重试，无结果可返回首页', async () => {
  bookService.recommendations.mockRejectedValueOnce(new Error('暂时不可用'))
    .mockResolvedValueOnce({ data: [] });
  renderPage();
  expect(await screen.findByText('暂时不可用')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: /重\s*试/ }));
  expect(await screen.findByText('去首页逛逛')).toHaveAttribute('href', '/');
});
