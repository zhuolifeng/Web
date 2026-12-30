import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Alert, Button, Card, Empty, Input, Rate, Spin, message } from 'antd';
import { bookService } from '../services/bookService';
import { useAuth } from '../context/AuthContext';
import './BookReviews.css';

const formatTime = (value) => (value ? new Date(value).toLocaleString('zh-CN') : '');

/** 图书评价区：评价和内嵌回复来自 MongoDB，均分与总数由聚合管道实时计算。 */
function BookReviews({ bookId }) {
  const { user, isAuthenticated } = useAuth();
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [rating, setRating] = useState(0);
  const [text, setText] = useState('');
  const [replyTo, setReplyTo] = useState(null);
  const [replyText, setReplyText] = useState('');
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await bookService.reviews(bookId);
      setData(res.data);
      setError('');
    } catch (err) {
      setError(err.message || '加载评价失败');
    }
  }, [bookId]);

  useEffect(() => { load(); }, [load]);

  const save = async (action, onSaved) => {
    setSaving(true);
    try {
      await action();
      onSaved();
      await load();
    } catch (err) {
      message.error(err.message || '提交失败');
    } finally {
      setSaving(false);
    }
  };

  const submitReview = () => save(
    () => bookService.addReview(bookId, { rating, text }),
    () => { setRating(0); setText(''); },
  );
  const submitReply = () => save(
    () => bookService.addReply(bookId, replyTo, replyText),
    () => { setReplyTo(null); setReplyText(''); },
  );

  if (!data) {
    return (
      <Card title="读者评价" className="reviews">
        {error
          ? <Alert type="warning" showIcon message={error} action={<Button onClick={load}>重试</Button>} />
          : <Spin />}
      </Card>
    );
  }

  const { stats, reviews } = data;
  const reviewed = isAuthenticated && reviews.some((r) => r.reviewer === user.username);

  return (
    <Card title="读者评价" className="reviews">
      {error && <Alert type="warning" showIcon message={error} action={<Button onClick={load}>重试</Button>} />}

      {stats.reviewCount > 0 && (
        <div className="reviews-summary">
          <strong>{stats.averageRating.toFixed(1)}</strong>
          <Rate disabled allowHalf value={Math.round(stats.averageRating * 2) / 2} />
          <span>{stats.reviewCount} 条评价，{stats.totalReplies} 条回复</span>
        </div>
      )}

      {!isAuthenticated ? (
        <p className="reviews-hint">
          <Link to="/login" state={{ from: { pathname: `/book/${bookId}` } }}>登录</Link>后可以评价和回复
        </p>
      ) : reviewed ? (
        <p className="reviews-hint">你已经评价过这本书</p>
      ) : (
        <div className="reviews-form">
          <Rate value={rating} onChange={setRating} />
          <Input.TextArea aria-label="评价内容" rows={3} maxLength={500} showCount
            placeholder="说说这本书怎么样" value={text} onChange={(e) => setText(e.target.value)} />
          <Button type="primary" loading={saving} disabled={!rating || !text.trim()} onClick={submitReview}>
            发表评价
          </Button>
        </div>
      )}

      {reviews.length === 0 ? <Empty description="还没有评价" /> : (
        <ul className="reviews-list">
          {reviews.map((review) => (
            <li key={review.id}>
              <div className="reviews-head">
                <strong>{review.reviewer}</strong>
                <Rate disabled value={review.rating} />
                <time>{formatTime(review.createdAt)}</time>
              </div>
              <p>{review.text}</p>

              {review.replies?.length > 0 && (
                <ul className="reviews-replies">
                  {review.replies.map((reply, index) => (
                    <li key={index}><strong>{reply.reviewer}</strong>：{reply.text}</li>
                  ))}
                </ul>
              )}

              {isAuthenticated && (replyTo === review.id ? (
                <div className="reviews-reply-form">
                  <Input aria-label="回复内容" maxLength={300} autoFocus value={replyText}
                    placeholder={`回复 ${review.reviewer}`} onChange={(e) => setReplyText(e.target.value)} />
                  <Button type="primary" loading={saving} disabled={!replyText.trim()} onClick={submitReply}>
                    发送
                  </Button>
                  <Button onClick={() => setReplyTo(null)}>取消</Button>
                </div>
              ) : (
                <Button type="link" size="small" className="reviews-reply-btn"
                  onClick={() => { setReplyTo(review.id); setReplyText(''); }}>
                  回复
                </Button>
              ))}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export default BookReviews;
