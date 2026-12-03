import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './ui/App'
import './ui/styles.css'
import './ui/matcher.css'
import './ui/health.css'
import './ui/board.css'
import './ui/training.css'
import './ui/polish.css'

createRoot(document.getElementById('root')!).render(
  <React.StrictMode><App /></React.StrictMode>,
)

