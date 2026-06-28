<template>
  <div id="app">
    <!-- 登录页单独渲染，避免登录页套用侧边栏和顶部栏。 -->
    <router-view v-if="isLoginPage" />

    <el-container v-else class="app-container">
      <el-aside width="230px" class="app-aside">
        <div class="brand">
          <div class="brand-logo">EEG</div>
          <div>
            <div class="brand-title">脑电音乐治疗</div>
            <div class="brand-subtitle">Emotion Music Platform</div>
          </div>
        </div>

        <el-menu
          :default-active="activeMenu"
          unique-opened
          background-color="#172033"
          text-color="#cbd5e1"
          active-text-color="#ffffff"
          @select="handleMenuSelect"
        >
          <template v-for="menu in sidebarMenus">
            <el-submenu
              v-if="menu.children && menu.children.length"
              :key="'submenu-' + menuIdentity(menu)"
              :index="menuIdentity(menu)"
            >
              <template slot="title">
                <i :class="menu.icon || 'el-icon-menu'"></i>
                <span>{{ menu.title }}</span>
              </template>

              <el-menu-item
                v-for="child in menu.children"
                :key="'child-' + menuIdentity(child)"
                :index="child.path"
              >
                <i :class="child.icon || 'el-icon-arrow-right'"></i>
                <span slot="title">{{ child.title }}</span>
              </el-menu-item>
            </el-submenu>

            <el-menu-item
              v-else
              :key="'item-' + menuIdentity(menu)"
              :index="menu.path"
            >
              <i :class="menu.icon || 'el-icon-menu'"></i>
              <span slot="title">{{ menu.title }}</span>
            </el-menu-item>
          </template>
        </el-menu>
      </el-aside>

      <el-container>
        <el-header class="app-header">
          <div class="header-left">基于 EEG 情绪识别的音乐干预推荐系统</div>

          <div class="header-right">
            <span class="tech-tag">Vue2 + Element UI</span>
            <el-tag size="mini" effect="plain">{{ currentRoleLabel }}</el-tag>

            <el-button
              type="danger"
              size="mini"
              plain
              icon="el-icon-switch-button"
              class="logout-btn"
              @click="handleLogout"
            >
              退出登录
            </el-button>
          </div>
        </el-header>

        <el-main class="app-main">
          <router-view />
        </el-main>
      </el-container>
    </el-container>
  </div>
</template>

<script>
const ROLE_LABELS = {
  user: '普通用户',
  researcher: '科研人员',
  admin: '管理员'
}

const FALLBACK_MENUS = [
  { menu_key: 'home', title: '系统首页', path: '/home', icon: 'el-icon-s-home', status: 'active', visible: true, children: [] }
]

export default {
  name: 'App',

  data () {
    return {
      userRefreshKey: 0,
      remoteMenus: [],
      menuLoaded: false
    }
  },

  computed: {
    isLoginPage () {
      return this.$route.path === '/login'
    },

    activeMenu () {
      return this.$route.path
    },

    currentUser () {
      this.userRefreshKey
      const text = localStorage.getItem('user') || sessionStorage.getItem('user') || '{}'
      try {
        return JSON.parse(text)
      } catch (e) {
        return {}
      }
    },

    currentRole () {
      return this.currentUser.role || 'user'
    },

    currentRoleLabel () {
      return this.currentUser.role_label || ROLE_LABELS[this.currentRole] || '普通用户'
    },

    sidebarMenus () {
      // 左侧栏必须使用 /rbac/my-menus 返回的当前角色菜单。
      // 不能使用 /rbac/menus，那是管理员菜单管理页查看全部菜单用的接口。
      if (this.menuLoaded) {
        const menus = this.filterVisibleMenus(this.remoteMenus)
        return menus.length ? menus : FALLBACK_MENUS
      }

      return FALLBACK_MENUS
    }
  },

  watch: {
    '$route.path' () {
      this.userRefreshKey += 1
    },

    isLoginPage (value) {
      if (!value) {
        this.loadMyMenus()
      } else {
        this.remoteMenus = []
        this.menuLoaded = false
      }
    }
  },

  created () {
    if (!this.isLoginPage) {
      this.loadMyMenus()
    }
  },

  methods: {
    menuIdentity (menu) {
      return String((menu && (menu.menu_key || menu.key || menu.path || menu.id)) || 'unknown')
    },

    filterVisibleMenus (menus) {
      if (!Array.isArray(menus)) return []

      return menus
        .filter((item) => {
          if (!item) return false
          if (item.status && item.status !== 'active') return false
          if (item.visible === false) return false
          return true
        })
        .map((item) => {
          const copied = Object.assign({}, item)
          copied.children = this.filterVisibleMenus(copied.children || [])
          return copied
        })
        .filter((item) => {
          const hasPath = !!item.path
          const hasChildren = Array.isArray(item.children) && item.children.length > 0
          return hasPath || hasChildren
        })
    },

    async loadMyMenus () {
      const token = localStorage.getItem('token') || sessionStorage.getItem('token') || ''
      if (!token) {
        this.remoteMenus = []
        this.menuLoaded = true
        return
      }

      try {
        let payload = null

        if (this.$http && this.$unwrap) {
          const resp = await this.$http.get('/rbac/my-menus')
          payload = this.$unwrap(resp)
        } else {
          const response = await fetch('/api/rbac/my-menus', {
            headers: {
              Authorization: `Bearer ${token}`
            }
          })
          const result = await response.json()
          payload = result.data || result
        }

        const menus = payload && Array.isArray(payload.menus) ? payload.menus : []
        this.remoteMenus = this.filterVisibleMenus(menus)
        this.menuLoaded = true
        this.updateStoredUserMenus(this.remoteMenus, payload ? payload.role_label : '')
      } catch (e) {
        console.warn('动态菜单加载失败，仅显示兜底首页菜单：', e)
        this.remoteMenus = []
        this.menuLoaded = true
      }
    },

    updateStoredUserMenus (menus, roleLabel) {
      const user = Object.assign({}, this.currentUser, {
        menus: menus,
        role_label: roleLabel || this.currentRoleLabel
      })
      const text = JSON.stringify(user)
      localStorage.setItem('user', text)
      localStorage.setItem('userInfo', text)
      localStorage.setItem('currentUser', text)
      sessionStorage.setItem('user', text)
      sessionStorage.setItem('userInfo', text)
      sessionStorage.setItem('currentUser', text)
      this.userRefreshKey += 1
    },

    handleMenuSelect (index) {
      if (!index || index.charAt(0) !== '/') {
        return
      }

      if (this.$route.path === index) {
        return
      }

      this.$router.push({ path: index }).catch((err) => {
        if (err && err.name === 'NavigationDuplicated') {
          return
        }
        console.error('菜单跳转失败：', err)
        this.$msg.error('页面跳转失败，请检查当前角色权限或路由配置')
      })
    },

    async handleLogout () {
      try {
        await fetch('/api/auth/logout', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${localStorage.getItem('token') || ''}`
          }
        })
      } catch (e) {
        console.warn('后端退出接口调用失败，前端继续退出：', e)
      }

      this.clearLoginStorage()
      this.remoteMenus = []
      this.menuLoaded = false

      if (this.$message) {
        this.$message.success('已退出登录')
      } else if (this.$msg) {
        this.$msg.success('已退出登录')
      }

      this.goLoginPage()
    },

    clearLoginStorage () {
      const loginKeys = ['token', 'user', 'userInfo', 'currentUser', 'isLogin']
      loginKeys.forEach((key) => {
        localStorage.removeItem(key)
        sessionStorage.removeItem(key)
      })
    },

    goLoginPage () {
      if (!this.$router) {
        window.location.replace('/login')
        return
      }

      this.$router.replace({ path: '/login' }).catch((err) => {
        if (err && err.name === 'NavigationDuplicated') {
          return
        }
        const fallbackUrl = this.$router.mode === 'history' ? '/login' : '/#/login'
        window.location.replace(fallbackUrl)
      })
    }
  }
}
</script>

<style scoped>
.app-container {
  min-height: 100vh;
}

.app-aside {
  background: #172033;
  color: #fff;
  box-shadow: 2px 0 10px rgba(15, 23, 42, 0.08);
}

.brand {
  height: 74px;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 18px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.brand-logo {
  width: 42px;
  height: 42px;
  border-radius: 12px;
  background: linear-gradient(135deg, #409eff, #67c23a);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 800;
  font-size: 13px;
}

.brand-title {
  font-size: 16px;
  font-weight: 700;
}

.brand-subtitle {
  margin-top: 3px;
  font-size: 11px;
  color: #94a3b8;
}

.app-header {
  height: 58px !important;
  background: #fff;
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid #e5e7eb;
  padding: 0 24px;
}

.header-left {
  font-weight: 700;
  color: #1f2937;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
  color: #8a94a6;
  font-size: 13px;
}

.tech-tag {
  color: #606266;
  font-size: 14px;
}

.logout-btn {
  margin-left: 8px;
}

.app-main {
  padding: 22px;
  overflow-y: auto;
}

.el-menu {
  border-right: none;
}
</style>
