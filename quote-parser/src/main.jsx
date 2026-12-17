import React from 'react';
import ReactDOM from 'react-dom/client';
import ParserPage from './ParserPage.jsx';
import './index.css';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <div className="container-root">
      <div className="bg-pattern" />
      <div className="app-wrapper">
        <ParserPage />
      </div>
    </div>
  </React.StrictMode>,
);
