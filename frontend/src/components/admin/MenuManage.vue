<template>
  <div class="menu-manage-page">
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>系统管理</el-breadcrumb-item>
      <el-breadcrumb-item>菜单管理</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <div>
          <div class="card-title">动态菜单管理</div>
          <div class="card-subtitle">
            菜单存放在数据库中，可配置菜单名称、路由、图标、排序和可访问角色。
          </div>
        </div>
        <div>
          <el-button icon="el-icon-refresh" :loading="loading" @click="loadMenus">刷新</el-button>
          <el-button type="primary" icon="el-icon-plus" @click="openCreate">新增菜单</el-button>
        </div>
      </div>

      <el-alert
        type="info"
        show-icon
        :closable="false"
        title="数据库菜单只控制左侧菜单显示；后端接口权限仍由 permission_required 统一校验。"
      ></el-alert>

      <el-table
        :data="menuTree"
        row-key="id"
        border
        stripe
        default-expand-all
        v-loading="loading"
        class="menu-table"
        :tree-props="{ children: 'children' }"
      >
        <el-table-column prop="title" label="菜单名称" min-width="180"></el-table-column>
        <el-table-column prop="path" label="路由" min-width="190" show-overflow-tooltip>
          <template slot-scope="scope">
            <span>{{ scope.row.path || '目录' }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="icon" label="图标" width="150" show-overflow-tooltip>
          <template slot-scope="scope">
            <i :class="scope.row.icon || 'el-icon-menu'"></i>
            <span class="icon-text">{{ scope.row.icon }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="sort_order" label="排序" width="80"></el-table-column>
        <el-table-column label="可访问角色" min-width="220">
          <template slot-scope="scope">
            <el-tag v-for="name in scope.row.role_labels" :key="name" size="mini" class="role-tag">
              {{ name }}
            </el-tag>
            <span v-if="!scope.row.role_labels || scope.row.role_labels.length === 0" class="muted">未分配</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template slot-scope="scope">
            <el-tag :type="isMenuActive(scope.row) ? 'success' : 'info'" size="mini">
              {{ isMenuActive(scope.row) ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="230" fixed="right">
          <template slot-scope="scope">
            <el-button size="mini" icon="el-icon-edit" @click="openEdit(scope.row)">编辑</el-button>
            <el-button
              size="mini"
              :type="isMenuActive(scope.row) ? 'danger' : 'success'"
              :icon="isMenuActive(scope.row) ? 'el-icon-close' : 'el-icon-check'"
              @click="toggleMenuStatus(scope.row)"
            >
              {{ isMenuActive(scope.row) ? '停用' : '启用' }}
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog
      :title="form.id ? '编辑菜单' : '新增菜单'"
      :visible.sync="dialogVisible"
      width="620px"
      :close-on-click-modal="false"
    >
      <el-form :model="form" label-width="110px">
        <el-form-item label="菜单标识">
          <el-input v-model="form.menu_key" :disabled="!!form.id" placeholder="例如 group_quality 或 quality"></el-input>
        </el-form-item>
        <el-form-item label="菜单名称">
          <el-input v-model="form.title" placeholder="例如 数据质控"></el-input>
        </el-form-item>
        <el-form-item label="上级菜单">
          <el-select v-model="form.parent_id" clearable filterable placeholder="不选则为一级菜单" style="width: 100%">
            <el-option
              v-for="item in parentOptions"
              :key="item.id"
              :label="item.title"
              :value="item.id"
            ></el-option>
          </el-select>
        </el-form-item>
        <el-form-item label="路由地址">
          <el-input v-model="form.path" placeholder="一级目录可为空，页面菜单填写 /data/quality"></el-input>
        </el-form-item>
        <el-form-item label="图标类名">
          <el-input v-model="form.icon" placeholder="例如 el-icon-finished"></el-input>
        </el-form-item>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="排序">
              <el-input v-model="form.sort_order" placeholder="数字越小越靠前"></el-input>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="启用状态">
              <el-switch v-model="form.visible" active-text="显示" inactive-text="隐藏"></el-switch>
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="可访问角色">
          <el-checkbox-group v-model="form.roles">
            <el-checkbox v-for="role in roles" :key="role.role" :label="role.role">
              {{ role.label }}
            </el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="form.description" type="textarea" :rows="3" placeholder="可选，说明该菜单用途"></el-input>
        </el-form-item>
      </el-form>

      <div slot="footer">
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveMenu">保存</el-button>
      </div>
    </el-dialog>
  </div>
</template>

<script>
export default {
  name: 'MenuManage',

  data () {
    return {
      menuTree: [],
      menuItems: [],
      roles: [],
      loading: false,
      saving: false,
      dialogVisible: false,
      form: this.emptyForm()
    }
  },

  computed: {
    parentOptions () {
      return this.menuItems.filter(item => !this.form.id || item.id !== this.form.id)
    }
  },

  created () {
    this.loadMenus()
  },

  methods: {
    emptyForm () {
      return {
        id: null,
        menu_key: '',
        title: '',
        parent_id: '',
        path: '',
        icon: '',
        sort_order: 0,
        visible: true,
        status: 'active',
        roles: [],
        description: ''
      }
    },

    isMenuActive (row) {
      return !!(row && row.status === 'active' && row.visible !== false)
    },

    async loadMenus () {
      this.loading = true
      try {
        const resp = await this.$http.get('/rbac/menus')
        const data = this.$unwrap(resp)
        this.menuTree = data.tree || []
        this.menuItems = data.items || []
        this.roles = data.roles || []
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '菜单列表加载失败')
      } finally {
        this.loading = false
      }
    },

    openCreate () {
      this.form = this.emptyForm()
      this.dialogVisible = true
    },

    openEdit (row) {
      this.form = Object.assign(this.emptyForm(), {
        id: row.id,
        menu_key: row.menu_key,
        title: row.title,
        parent_id: row.parent_id || '',
        path: row.path || '',
        icon: row.icon || '',
        sort_order: row.sort_order || 0,
        visible: this.isMenuActive(row),
        status: this.isMenuActive(row) ? 'active' : 'disabled',
        roles: row.roles || [],
        description: row.description || ''
      })
      this.dialogVisible = true
    },

    async saveMenu () {
      if (!this.form.menu_key) {
        this.$msg.warning('请输入菜单标识')
        return
      }
      if (!this.form.title) {
        this.$msg.warning('请输入菜单名称')
        return
      }

      this.saving = true
      try {
        const payload = Object.assign({}, this.form, {
          parent_id: this.form.parent_id || null,
          status: this.form.visible ? 'active' : 'disabled'
        })
        if (this.form.id) {
          await this.$http.put(`/rbac/menus/${this.form.id}`, payload)
        } else {
          await this.$http.post('/rbac/menus', payload)
        }
        this.$msg.success('菜单保存成功，相关用户重新登录后生效')
        this.dialogVisible = false
        await this.loadMenus()
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '菜单保存失败')
      } finally {
        this.saving = false
      }
    },

    async toggleMenuStatus (row) {
      if (!row || !row.id) return

      const active = this.isMenuActive(row)
      const nextStatus = active ? 'disabled' : 'active'
      const actionText = active ? '停用' : '启用'

      try {
        await this.$confirm(
          `确定要${actionText}菜单「${row.title}」吗？`,
          `${actionText}确认`,
          {
            confirmButtonText: actionText,
            cancelButtonText: '取消',
            type: active ? 'warning' : 'success'
          }
        )

        await this.$http.put(`/rbac/menus/${row.id}`, {
          id: row.id,
          menu_key: row.menu_key,
          title: row.title,
          parent_id: row.parent_id || null,
          path: row.path || '',
          icon: row.icon || '',
          sort_order: row.sort_order || 0,
          visible: nextStatus === 'active',
          status: nextStatus,
          roles: row.roles || [],
          description: row.description || ''
        })

        this.$msg.success(`菜单已${actionText}，相关用户重新登录后生效`)
        await this.loadMenus()
      } catch (e) {
        if (e === 'cancel' || e === 'close') return
        this.$msg.error(this.pickErrorMessage(e) || `${actionText}失败`)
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

.menu-table {
  margin-top: 16px;
}

.role-tag {
  margin-right: 6px;
  margin-bottom: 4px;
}

.icon-text {
  margin-left: 6px;
  color: #64748b;
}

.muted {
  color: #94a3b8;
  font-size: 13px;
}
</style>
