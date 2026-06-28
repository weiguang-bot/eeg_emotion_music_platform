import Vue from 'vue'
import App from './App.vue'
import router from './router'
import axios from 'axios'
import qs from 'qs'
import './plugins/element'
import './assets/css/global.css'

Vue.config.productionTip = false

axios.defaults.baseURL = '/api'
axios.defaults.timeout = 120000

axios.interceptors.request.use(
  config => {
    const token = localStorage.getItem('token') || sessionStorage.getItem('token')
    if (token) {
      config.headers = config.headers || {}
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  error => Promise.reject(error)
)

axios.interceptors.response.use(
  response => response,
  error => {
    const status = error.response && error.response.status
    const msg = error.response && error.response.data && error.response.data.message
      ? error.response.data.message
      : (error.message || '接口请求失败')

    if (status === 401) {
      localStorage.removeItem('token')
      localStorage.removeItem('user')
      localStorage.removeItem('userInfo')
      localStorage.removeItem('currentUser')
      localStorage.removeItem('isLogin')
      sessionStorage.clear()
      if (router.currentRoute.path !== '/login') {
        router.replace('/login').catch(() => {})
      }
    }

    Vue.prototype.$msg.error(msg)
    return Promise.reject(error)
  }
)

Vue.prototype.$http = axios
Vue.prototype.$qs = qs

Vue.prototype.$unwrap = function (resp) {
  const body = resp && resp.data !== undefined ? resp.data : resp
  if (body && Object.prototype.hasOwnProperty.call(body, 'data')) return body.data
  return body
}

Vue.prototype.$okMsg = function (msg) {
  this.$msg.success(msg || '操作成功')
}

new Vue({
  router,
  render: h => h(App)
}).$mount('#app')
