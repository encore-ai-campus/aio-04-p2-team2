import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import ApiLoading from './components/ApiLoading.jsx'
import { installApiLoading } from './components/apiLoading.js'
import './style.css'

installApiLoading()
createRoot(document.getElementById('root')).render(<><App /><ApiLoading /></>)
