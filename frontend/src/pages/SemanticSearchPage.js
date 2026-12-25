import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Alert, Button, Empty, Spin } from 'antd';
import { ArrowRightOutlined, BulbOutlined, SearchOutlined } from '@ant-design/icons';
import { bookService } from '../services/bookService';
import './SemanticSearchPage.css';

const examples = ['输掉祖产后怎样熬过苦难', '大脑怎样做决定', '讲述宇宙文明生存博弈的硬核科幻', '想看一本关于分布式系统底层原理的经典技术书'];

function noSharedHan(query, book) {
  const chars = query.match(/\p{Script=Han}/gu) || [];
  const text = [book.title, book.author, book.category, book.description].join('');
  return chars.length > 0 && chars.every(c => !text.includes(c));
}

function Results({ query, books }) {
  if (!books.length) return <Empty description="没有符合条件的图书，试试放宽筛选条件" />;
  return (
    <>
      <div className="semantic-summary">
        <h2>找到 {books.length} 本书</h2>
        <span>按余弦相似度从高到低排列</span>
      </div>
      {noSharedHan(query, books[0]) && (
        <p className="semantic-note"><BulbOutlined /> 《{books[0].title}》的书名、作者、分类和简介与搜索语句没有重复的汉字。</p>
      )}
      <ol className="semantic-grid">
        {books.map(book => (
          <li key={book.bookId}>
            <Link className="semantic-card" to={`/book/${book.bookId}`}>
              <div className="semantic-cover">
                <span>{book.category}</span>
                {book.coverImg && <img src={book.coverImg} alt="" />}
                <strong>相似度 {book.score.toFixed(4)}</strong>
              </div>
              <div className="semantic-info">
                <h3>{book.title}</h3>
                <span>{book.author}</span>
                <p>{book.description}</p>
                <div><b>{book.price}</b><span>查看详情 <ArrowRightOutlined /></span></div>
              </div>
            </Link>
          </li>
        ))}
      </ol>
    </>
  );
}

export default function SemanticSearchPage() {
  const [params, setParams] = useSearchParams();
  const [categories, setCategories] = useState([]);
  const [books, setBooks] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const q = params.get('q') || '';

  useEffect(() => {
    let active = true;
    bookService.list().then(({ data }) => {
      if (active) setCategories([...new Set(data.map(b => b.category).filter(Boolean))]);
    }).catch(() => { /* 分类列表不可用时仍允许输入分类名 */ });
    return () => { active = false; };
  }, []);

  // 结果与已提交的 URL 同步，返回详情前的页面时可恢复搜索条件。
  useEffect(() => {
    if (!q) return;
    let active = true;
    setLoading(true);
    setError('');
    bookService.semanticSearch(Object.fromEntries(params))
      .then(res => { if (active) setBooks(res.data); })
      .catch(err => { if (active) setError(err.message || '搜索失败'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [params, q, attempt]);

  function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const next = new URLSearchParams();
    for (const [key, value] of form) {
      if (value.trim()) next.set(key, value.trim());
    }
    if (!next.has('q')) return;
    if (next.toString() === params.toString()) setAttempt(a => a + 1);
    else setParams(next);
  }

  return (
    <section className="semantic" aria-labelledby="semantic-heading">
      <h1 id="semantic-heading">AI 语义搜书</h1>
      <p>描述一段情节、一个问题，或你想了解的主题。</p>
      <form key={params.toString()} onSubmit={submit}>
        <div className="semantic-query">
          <input aria-label="搜索语句" name="q" type="search" required pattern=".*\S.*" maxLength={300}
            defaultValue={q} placeholder="想读什么样的书？" />
          <Button htmlType="submit" type="primary" icon={<SearchOutlined />} size="large">搜书</Button>
        </div>
        <div className="semantic-filters">
          <label>图书分类
            {categories.length ? (
              <select name="category" defaultValue={params.get('category') || ''}>
                <option value="">全部分类</option>
                {categories.map(c => <option key={c}>{c}</option>)}
              </select>
            ) : <input name="category" defaultValue={params.get('category') || ''} placeholder="全部分类" />}
          </label>
          <label>最高价（元）
            <input name="maxPrice" type="number" min="0" max="9999999" step="0.01"
              placeholder="不限" defaultValue={params.get('maxPrice') || ''} />
          </label>
          <label>最多显示
            <select name="topK" defaultValue={params.get('topK') || '3'}>
              {[1, 3, 5, 10, 20].map(n => <option key={n} value={n}>{n} 本</option>)}
            </select>
          </label>
          <button type="reset" onClick={() => setParams({})}>清空</button>
        </div>
      </form>
      <div className="semantic-examples">
        <span>试试这些</span>
        {examples.map(text => <button key={text} onClick={() => setParams({ q: text })}>{text}</button>)}
      </div>
      <div aria-live="polite">
        {q && (loading ? <Spin size="large" /> : error ? (
          <Alert type="warning" showIcon message={error}
            action={<Button onClick={() => setAttempt(a => a + 1)}>重试</Button>} />
        ) : <Results query={q} books={books} />)}
      </div>
    </section>
  );
}
