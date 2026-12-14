import { useSyncExternalStore } from 'react'
import CarLoader from './CarLoader.jsx'
import { isApiLoading, subscribeApiLoading } from './apiLoading.js'

export default function ApiLoading() {
  const loading = useSyncExternalStore(subscribeApiLoading, isApiLoading)
  return loading ? <CarLoader label="서버 요청을 처리하는 중" /> : null
}
