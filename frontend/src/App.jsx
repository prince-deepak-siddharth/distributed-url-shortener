import { useState } from 'react';
import axios from 'axios';
import { Link2, Copy, Check, ArrowRight } from 'lucide-react';
import './index.css';

function App() {
  const [url, setUrl] = useState('');
  const [shortUrl, setShortUrl] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);

  // Use environment variable for the backend URL, fallback to localhost for development
  const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'; 
  
  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!url) return;

    setIsLoading(true);
    setError('');
    setShortUrl('');
    setCopied(false);

    try {
      // Basic validation
      let submitUrl = url;
      if (!submitUrl.startsWith('http://') && !submitUrl.startsWith('https://')) {
        submitUrl = 'https://' + submitUrl;
      }

      const response = await axios.post(`${API_BASE}/shorten`, {
        original_url: submitUrl
      });
      
      // The backend already returns the full shortened URL
      setShortUrl(response.data.short_url);
    } catch (err) {
      setError('Failed to shorten URL. Please check the format and try again.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleCopy = () => {
    navigator.clipboard.writeText(shortUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="container">
      <div className="header">
        <h1>Nano URL</h1>
        <p>Lightning-fast distributed URL shortener</p>
      </div>

      <div className="glass-panel">
        <form onSubmit={handleSubmit}>
          <div className="input-group">
            <Link2 className="input-icon" />
            <input
              type="text"
              className="url-input"
              placeholder="Paste your long URL here..."
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              disabled={isLoading}
            />
          </div>

          <button type="submit" className="submit-btn" disabled={isLoading || !url}>
            {isLoading ? (
              <div className="loading-spinner"></div>
            ) : (
              <>
                <span>Shorten URL</span>
                <ArrowRight size={20} />
              </>
            )}
          </button>
        </form>

        {error && <div className="error-message">{error}</div>}

        {shortUrl && (
          <div className="result-container">
            <div className="result-box">
              <a href={shortUrl} target="_blank" rel="noopener noreferrer" className="short-url">
                {shortUrl}
              </a>
              <button 
                className={`copy-btn ${copied ? 'copied' : ''}`}
                onClick={handleCopy}
                title="Copy to clipboard"
              >
                {copied ? <Check size={20} /> : <Copy size={20} />}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default App;
