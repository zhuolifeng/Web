import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Alert, Button, Empty, Spin } from 'antd';
import { ArrowRightOutlined, TeamOutlined } from '@ant-design/icons';
import { bookService } from '../services/bookService';
import './RecommendationsPage.css';

function RecommendationsPage() {
  const [books, setBooks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    bookService.recommendations()
      .then(res => { if (active) setBooks(res.data || []); })
      .catch(err => { if (active) setError(err.message || '加载推荐失败'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [attempt]);

  return (
    <section className="reading" aria-labelledby="reading-title">
      <h1 id="reading-title">好友在读</h1>
      <p>从好友和好友的好友买过的书里，挑出你还没买过的，按购买人数排序。</p>
      {loading ? <Spin size="large" /> : error ? (
        <Alert type="warning" showIcon message={error}
          action={<Button onClick={() => setAttempt(a => a + 1)}>重试</Button>} />
      ) : books.length === 0 ? (
        <Empty description="暂时没有新的好友推荐">
          <Link to="/">去首页逛逛</Link>
        </Empty>
      ) : (
        <ol className="reading-grid">
          {books.map(book => (
            <li key={book.bookId}>
              <Link className="reading-book" to={`/book/${book.bookId}`}>
                <div className="reading-cover">
                  {book.coverImg && <img src={book.coverImg} alt="" />}
                </div>
                <div className="reading-info">
                  <span className="reading-count"><TeamOutlined /> {book.friendCount} 位好友买过</span>
                  <h2>{book.title}</h2>
                  <div className="reading-author">{book.author}</div>
                  <div className="reading-bottom">
                    {book.category}
                    <span>查看详情 <ArrowRightOutlined /></span>
                  </div>
                </div>
              </Link>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export default RecommendationsPage;
