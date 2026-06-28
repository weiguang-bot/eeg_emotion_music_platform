<template>
  <div class="role-manage-page">
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>系统管理</el-breadcrumb-item>
      <el-breadcrumb-item>角色管理</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <div>
          <div class="card-title">角色菜单权限配置</div>
          <div class="card-subtitle">
            本页只配置前端菜单入口。接口权限不在页面展示，仍由后端 RBAC 装饰器统一校验。
          </div>
        </div>
        <el-button icon="el-icon-refresh" :loading="loading" @click="loadRoles">刷新</el-button>
      </div>

      <el-row :gutter="18">
        <el-col :span="8">
          <el-table
            :data="roles"
            border
            stripe
            highlight-current-row
            v-loading="loading"
            @current-change="handleRoleChange"
          >
            <el-table-column prop="role_name" label="角色" width="110"></el-table-column>
            <el-table-column prop="description" label="说明" min-width="220" show-overflow-tooltip></el-table-column>
          </el-table>
        </el-col>

        <el-col :span="16">
          <el-card shadow="never" class="inner-card">
            <div slot="header" class="card-header-row">
              <span>{{ selectedRole ? selectedRole.role_name : '请选择角色' }}</span>
              <el-button
                type="primary"
                icon="el-icon-check"
                :loading="saving"
                :disabled="!selectedRole"
                @click="saveRoleMenus"
              >
                保存菜单权限
              </el-button>
            </div>

            <el-alert
              v-if="selectedRole"
              type="info"
              :closable="false"
              show-icon
              :title="selectedRole.description"
              class="role-alert"
            ></el-alert>

            <el-tree
              ref="menuTree"
              :data="menuTree"
              show-checkbox
              node-key="id"
              default-expand-all
              :props="treeProps"
              class="menu-tree"
            >
              <span slot-scope="{ node, data }" class="tree-node">
                <span>
                  <i :class="data.icon || 'el-icon-menu'"></i>
                  {{ node.label }}
                </span>
                <span class="tree-path">{{ data.path || '目录' }}</span>
              </span>
            </el-tree>
          </el-card>
        </el-col>
      </el-row>
    </el-card>
  </div>
</template>

<script>
export default {
  name: 'RoleManage',

  data () {
    return {
      roles: [],
      menuTree: [],
      selectedRole: null,
      loading: false,
      saving: false,
      treeProps: {
        label: 'title',
        children: 'children'
      }
    }
  },

  created () {
    this.loadRoles()
  },

  methods: {
    async loadRoles () {
      this.loading = true
      try {
        const resp = await this.$http.get('/rbac/roles')
        const data = this.$unwrap(resp)
        this.roles = Array.isArray(data) ? data : []
        this.menuTree = this.roles.length ? (this.roles[0].menu_tree || []) : []
        if (this.roles.length) {
          this.selectedRole = this.roles[0]
          this.$nextTick(() => this.setCheckedMenus(this.selectedRole.checked_menu_ids || []))
        }
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '角色列表加载失败')
      } finally {
        this.loading = false
      }
    },

    handleRoleChange (row) {
      if (!row) return
      this.selectedRole = row
      this.menuTree = row.menu_tree || this.menuTree
      this.$nextTick(() => this.setCheckedMenus(row.checked_menu_ids || []))
    },

    setCheckedMenus (ids) {
      if (!this.$refs.menuTree) return
      this.$refs.menuTree.setCheckedKeys(ids || [])
    },

    async saveRoleMenus () {
      if (!this.selectedRole || !this.$refs.menuTree) return

      const checked = this.$refs.menuTree.getCheckedKeys()
      const halfChecked = this.$refs.menuTree.getHalfCheckedKeys()
      const menuIds = Array.from(new Set(checked.concat(halfChecked)))

      this.saving = true
      try {
        await this.$http.put(`/rbac/roles/${this.selectedRole.role_key || this.selectedRole.role}/menus`, {
          menu_ids: menuIds
        })
        this.$msg.success('角色菜单权限已保存，相关用户重新登录后生效')
        await this.loadRoles()
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '菜单权限保存失败')
      } finally {
        this.saving = false
      }
    },

    pickErrorMessage (e) {
      if (!e || !e.response || !e.response.data) return ''
      const data = e.response.data
      return data.message || data.msg || data.error || ''
    }
  }
}
</script>

<style scoped>
.card-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}

.card-title {
  font-size: 18px;
  font-weight: 700;
  color: #1f2937;
}

.card-subtitle {
  margin-top: 5px;
  font-size: 13px;
  color: #8a94a6;
}

.inner-card {
  min-height: 520px;
}

.role-alert {
  margin-bottom: 14px;
}

.menu-tree {
  max-height: 520px;
  overflow-y: auto;
  padding: 8px 0;
}

.tree-node {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-right: 18px;
}

.tree-path {
  font-size: 12px;
  color: #94a3b8;
}
</style>
