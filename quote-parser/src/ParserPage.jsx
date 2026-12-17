import React, { useEffect, useRef, useState } from 'react';
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import { MAX_PAGES, buildRequest, parseReply, readStreamChunk, toCsv } from './lib/quote.js';

const ACCEPT = '.pdf,.txt,.csv,image/*';

// Model output is data, not markup: show nested values as text instead of letting React choke on them.
const show = (value) => (value !== null && typeof value === 'object' ? JSON.stringify(value) : value ?? '');

const readAsDataUrl = (blob) =>
  new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error('The file could not be read.'));
    reader.readAsDataURL(blob);
  });

// Photos are scaled down to 1600px wide: plenty for the model, and much smaller to send.
async function imageToDataUrl(file, maxWidth = 1600) {
  const img = new Image();
  img.src = await readAsDataUrl(file);
  await img.decode();
  const scale = Math.min(1, maxWidth / img.width);
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(img.width * scale);
  canvas.height = Math.round(img.height * scale);
  canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/jpeg', 0.85);
}

// Every page becomes an image, so scans and digital PDFs take the same path.
async function pdfToDataUrls(file) {
  const pdfjs = await import('pdfjs-dist'); // loaded on first PDF, so the page itself stays small
  pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;
  const pdf = await pdfjs.getDocument({ data: await file.arrayBuffer() }).promise;
  const pages = [];
  for (let i = 1; i <= Math.min(pdf.numPages, MAX_PAGES); i++) {
    const page = await pdf.getPage(i);
    const viewport = page.getViewport({ scale: 1.5 });
    const canvas = document.createElement('canvas');
    canvas.width = viewport.width;
    canvas.height = viewport.height;
    await page.render({ canvas, viewport }).promise;
    pages.push(canvas.toDataURL('image/jpeg', 0.85));
  }
  return { pages, skipped: Math.max(0, pdf.numPages - MAX_PAGES) };
}

export default function ParserPage() {
  const [uiState, setUiState] = useState('upload'); // upload, processing, result
  const [result, setResult] = useState({ summary: null, items: [] });
  const [previews, setPreviews] = useState([]);
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [elapsed, setElapsed] = useState(0);
  const [status, setStatus] = useState('');

  const abortRef = useRef(null);
  const timerRef = useRef(null);
  const fileInputRef = useRef(null);

  useEffect(() => () => {
    abortRef.current?.abort();
    clearInterval(timerRef.current);
  }, []);

  const fail = (message) => {
    setError(message);
    setUiState('upload');
  };

  async function start(file) {
    setError('');
    setNote('');
    setUiState('processing');
    setStatus('Reading the file...');
    const began = Date.now();
    clearInterval(timerRef.current);
    timerRef.current = setInterval(() => setElapsed(((Date.now() - began) / 1000).toFixed(1)), 100);

    try {
      let input;
      if (file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf')) {
        setStatus('Rendering the pages...');
        const { pages, skipped } = await pdfToDataUrls(file);
        if (skipped) setNote(`Only the first ${MAX_PAGES} pages were read. ${skipped} more were skipped.`);
        input = { images: pages };
      } else if (file.type.startsWith('image/')) {
        input = { images: [await imageToDataUrl(file)] };
      } else if (/\.(txt|csv)$/i.test(file.name)) {
        input = { text: await file.text() };
      } else {
        throw new Error('Use a PDF, an image, or a .txt or .csv file.');
      }
      setPreviews(input.images ?? []);
      await extract(input);
    } catch (err) {
      if (err.name !== 'AbortError') fail(err.message);
    } finally {
      clearInterval(timerRef.current);
    }
  }

  async function extract(input) {
    abortRef.current?.abort();
    abortRef.current = new AbortController();
    setStatus('Sending to the model...');

    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(buildRequest(input)),
      signal: abortRef.current.signal,
    });
    if (response.status === 401) throw new Error('The OpenAI key is missing or wrong. Add OPENAI_API_KEY to .env and restart.');
    if (!response.ok) throw new Error(`The model request failed (HTTP ${response.status}). Please try again.`);

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let reply = '';
    let buffer = '';
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const { tokens, rest } = readStreamChunk(buffer + decoder.decode(value, { stream: true }));
      buffer = rest;
      reply += tokens.join('');
      const rows = (reply.match(/"description"/g) || []).length;
      setStatus(rows ? `Reading line items... ${rows} so far` : 'Reading the summary...');
    }

    setResult(parseReply(reply));
    setUiState('result');
  }

  function onPick(e) {
    const file = e.target.files[0];
    e.target.value = ''; // so picking the same file again still triggers a change
    if (file) start(file);
  }

  function onDrop(e) {
    e.preventDefault();
    e.currentTarget.classList.remove('dragover');
    const file = e.dataTransfer.files[0];
    if (file) start(file);
  }

  function downloadCsv() {
    const url = URL.createObjectURL(new Blob([toCsv(result.items)], { type: 'text/csv;charset=utf-8' }));
    const a = Object.assign(document.createElement('a'), { href: url, download: 'quote-line-items.csv' });
    a.click();
    URL.revokeObjectURL(url);
  }

  const { summary, items } = result;
  const columns = [...new Set(items.flatMap((row) => Object.keys(row)))];

  return (
    <div id="parserPage" className={`page ${uiState === 'result' ? 'result-area-active' : ''}`}>
      <div className="page-header" style={{ textAlign: 'center', marginBottom: '3rem' }}>
        <h2>Quote Parser</h2>
        <p className="text-secondary">Drop a supplier quote. Get the line items, the total and the red flags back as a table.</p>
      </div>

      <main className="surface-card">
        {uiState === 'upload' && (
          <section className="upload-area">
            <input type="file" ref={fileInputRef} hidden onChange={onPick} accept={ACCEPT} />
            <div
              className="upload-content"
              role="button"
              tabIndex={0}
              onClick={() => fileInputRef.current.click()}
              onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && fileInputRef.current.click()}
              onDragOver={(e) => { e.preventDefault(); e.currentTarget.classList.add('dragover'); }}
              onDragLeave={(e) => e.currentTarget.classList.remove('dragover')}
              onDrop={onDrop}
            >
              <div className="upload-icon-container"><i className="fa-solid fa-cloud-arrow-up" aria-hidden="true" /></div>
              <h2>Drop your quote here</h2>
              <p>PDF, scan, photo, or a .txt or .csv file. Up to {MAX_PAGES} pages are read.</p>
              <span className="btn btn-secondary" style={{ marginTop: '1rem' }}>Choose a file</span>
            </div>
            {error && (
              <p role="alert" style={{ marginTop: '1.5rem', color: '#be123c', textAlign: 'center' }}>{error}</p>
            )}
          </section>
        )}

        {uiState === 'processing' && (
          <section className="processing-area" aria-live="polite">
            <div className="scanner-ui"><div className="file-icon"><i className="fa-regular fa-file-pdf" aria-hidden="true" /></div><div className="scanner-line" /></div>
            <div className="timer-display">{elapsed}s</div>
            <div className="live-status-console"><div className="status-message">{status}</div></div>
            <button className="btn btn-secondary btn-sm" style={{ marginTop: '1.5rem' }} onClick={() => { abortRef.current?.abort(); setUiState('upload'); }}>
              Cancel
            </button>
          </section>
        )}

        {uiState === 'result' && (
          <section className="result-area">
            <div className="result-header">
              <div>
                <h3 style={{ marginBottom: '0.25rem' }}>Quote summary</h3>
                <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>
                  {items.length} line {items.length === 1 ? 'item' : 'items'} from {previews.length || 1} {previews.length > 1 ? 'pages' : 'page'}
                </p>
                {note && <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>{note}</p>}
              </div>
              <div className="result-actions-top">
                <button className="btn btn-secondary btn-sm" onClick={() => setUiState('upload')}>
                  <i className="fa-solid fa-arrow-left" aria-hidden="true" /> Read another quote
                </button>
                <button className="btn btn-primary btn-sm" onClick={downloadCsv} disabled={!items.length}>
                  <i className="fa-solid fa-file-csv" aria-hidden="true" /> Download CSV
                </button>
              </div>
            </div>

            <div className="summary-board" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '1.5rem', marginBottom: '3rem', background: 'var(--accent-light)', padding: '1.5rem', borderRadius: '16px' }}>
              <div className="summary-card">
                <h4 style={{ fontSize: '0.75rem', textTransform: 'uppercase', color: 'var(--accent)', marginBottom: '0.5rem' }}>Total</h4>
                <p style={{ fontSize: '1.5rem', fontWeight: 800 }}>{show(summary.total_value) || 'Not stated'}</p>
              </div>
              <div className="summary-card">
                <h4 style={{ fontSize: '0.75rem', textTransform: 'uppercase', color: 'var(--accent)', marginBottom: '0.5rem' }}>Payment terms</h4>
                <p style={{ fontSize: '0.95rem', fontWeight: 500 }}>{show(summary.payment_terms) || 'Not stated'}</p>
              </div>
              {summary.key_findings.length > 0 && (
                <div className="summary-card" style={{ gridColumn: '1 / -1' }}>
                  <h4 style={{ fontSize: '0.75rem', textTransform: 'uppercase', color: 'var(--accent)', marginBottom: '0.5rem' }}>Key points</h4>
                  <ul style={{ fontSize: '0.9rem', paddingLeft: '1.2rem' }}>
                    {summary.key_findings.map((f, i) => <li key={i} style={{ marginBottom: '0.25rem' }}>{show(f)}</li>)}
                  </ul>
                </div>
              )}
              {summary.red_flags.length > 0 && (
                <div className="summary-card" style={{ gridColumn: '1 / -1', background: '#fff1f2', padding: '1rem', borderRadius: '12px', border: '1px solid #fecdd3' }}>
                  <h4 style={{ fontSize: '0.75rem', textTransform: 'uppercase', color: '#be123c', marginBottom: '0.5rem' }}>Check before you order</h4>
                  <ul style={{ fontSize: '0.9rem', paddingLeft: '1.2rem', color: '#9f1239' }}>
                    {summary.red_flags.map((f, i) => <li key={i} style={{ marginBottom: '0.25rem' }}>{show(f)}</li>)}
                  </ul>
                </div>
              )}
            </div>

            {previews.length > 0 && (
              <div style={{ marginBottom: '2rem' }}>
                <div className="panel-label">Pages read</div>
                <div style={{ display: 'flex', gap: '1rem', overflowX: 'auto', padding: '1rem', background: '#f8fafc', borderRadius: '12px', border: '1px solid var(--border-color)' }}>
                  {previews.map((url, i) => (
                    <div key={i} style={{ flex: '0 0 180px', height: '240px', background: 'white', borderRadius: '4px', border: '1px solid #e2e8f0', padding: '4px' }}>
                      <img src={url} alt={`Page ${i + 1}`} style={{ width: '100%', height: '100%', objectFit: 'contain' }} />
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="panel-label">Line items</div>
            {items.length === 0 ? (
              <p style={{ color: 'var(--text-secondary)' }}>No line items were found in this document.</p>
            ) : (
              <div className="modern-table-container">
                <table className="modern-table">
                  <thead>
                    <tr>{columns.map((c) => <th key={c}>{c.replaceAll('_', ' ')}</th>)}</tr>
                  </thead>
                  <tbody>
                    {items.map((row, i) => (
                      <tr key={i}>{columns.map((c) => <td key={c}>{show(row[c])}</td>)}</tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
