import { fireEvent, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';
import { MemoryRouter } from 'react-router-dom';
import SemanticSearchPage from '../pages/SemanticSearchPage';
import { bookService } from '../services/bookService';

jest.mock('../services/bookService', () => ({
  bookService: { list: jest.fn(), semanticSearch: jest.fn() }
}));

const book = { bookId: 3, title: '活着', author: '余华', category: '文学小说',
  description: '福贵赌光了家业。', price: '¥35.00', score: 0.39517912 };

function show() {
  bookService.list.mockResolvedValue({ data: [book] });
  render(<MemoryRouter><SemanticSearchPage /></MemoryRouter>);
}

test('提交自然语言与筛选条件，展示分数、简介、价格和书号链接', async () => {
  bookService.semanticSearch.mockResolvedValueOnce({ data: [book] });
  show();
  await screen.findByRole('option', { name: '文学小说' });
  fireEvent.change(screen.getByLabelText('搜索语句'), { target: { value: ' 输掉祖产 ' } });
  fireEvent.change(screen.getByLabelText('图书分类'), { target: { value: '文学小说' } });
  fireEvent.change(screen.getByLabelText('最高价（元）'), { target: { value: '35' } });
  fireEvent.change(screen.getByLabelText('最多显示'), { target: { value: '1' } });
  fireEvent.click(screen.getByRole('button', { name: /搜\s*书/ }));
  const result = await screen.findByRole('link');
  expect(bookService.semanticSearch).toHaveBeenCalledWith({
    q: '输掉祖产', category: '文学小说', maxPrice: '35', topK: '1',
  });
  expect(result).toHaveAttribute('href', '/book/3');
  for (const text of ['活着', '福贵赌光了家业。', '¥35.00', '相似度 0.3952']) {
    expect(result).toHaveTextContent(text);
  }
  expect(screen.getByText(/没有重复的汉字/)).toBeInTheDocument();
  fireEvent.click(screen.getByText('清空'));
  expect(screen.getByLabelText('搜索语句')).toHaveValue('');
  expect(screen.queryByRole('link')).toBeNull();
});

test('示例触发请求，服务异常可重试，空结果有提示', async () => {
  bookService.semanticSearch.mockRejectedValueOnce(new Error('模型服务离线'))
    .mockResolvedValueOnce({ data: [] });
  show();
  fireEvent.click(screen.getByText('大脑怎样做决定'));
  expect(await screen.findByText('模型服务离线')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: /重\s*试/ }));
  expect(await screen.findByText(/没有符合条件的图书/)).toBeInTheDocument();
});
