<template>
  <div>
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>系统管理</el-breadcrumb-item>
      <el-breadcrumb-item>用户管理</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header">新增系统用户</div>
      <el-form :model="createForm" label-width="90px">
        <el-row :gutter="18">
          <el-col :span="8">
            <el-form-item label="用户名">
              <el-input v-model.trim="createForm.username" placeholder="请输入 3-30 个字符"></el-input>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="初始密码">
              <el-input v-model="createForm.password" show-password placeholder="不填默认 123456"></el-input>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="用户角色">
              <el-select v-model="createForm.role" placeholder="请选择角色" style="width: 100%">
                <el-option label="普通用户" value="user"></el-option>
                <el-option label="科研人员" value="researcher"></el-option>
                <el-option label="管理员" value="admin"></el-option>
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item>
          <el-button type="primary" icon="el-icon-plus" :loading="creating" @click="createUser">新增用户</el-button>
          <el-button @click="resetCreateForm">清空</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <span>用户列表</span>
        <el-button icon="el-icon-refresh" :loading="loading" @click="loadUsers">刷新</el-button>
      </div>

      <el-table :data="users" border stripe v-loading="loading">
        <el-table-column prop="id" label="ID" width="80"></el-table-column>
        <el-table-column prop="username" label="用户名" min-width="160" show-overflow-tooltip></el-table-column>
        <el-table-column label="角色" width="180">
          <template slot-scope="scope">
            <el-select v-model="scope.row.role" size="small" @change="updateRole(scope.row)">
              <el-option label="普通用户" value="user"></el-option>
              <el-option label="科研人员" value="researcher"></el-option>
              <el-option label="管理员" value="admin"></el-option>
            </el-select>
          </template>
        </el-table-column>
        <el-table-column prop="role_label" label="角色名称" width="120"></el-table-column>
        <el-table-column prop="created_at" label="创建时间" min-width="180" show-overflow-tooltip></el-table-column>
        <el-table-column label="操作" width="220" fixed="right">
          <template slot-scope="scope">
            <el-button size="mini" @click="openResetPassword(scope.row)">重置密码</el-button>
            <el-button size="mini" type="danger" plain @click="deleteUser(scope.row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog title="重置密码" :visible.sync="passwordDialogVisible" width="420px" :close-on-click-modal="false">
      <el-form label-width="90px">
        <el-form-item label="用户">
          <span>{{ selectedUser ? selectedUser.username : '' }}</span>
        </el-form-item>
        <el-form-item label="新密码">
          <el-input v-model="newPassword" show-password placeholder="至少 6 位"></el-input>
        </el-form-item>
      </el-form>
      <div slot="footer">
        <el-button @click="passwordDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingPassword" @click="resetPassword">保存</el-button>
      </div>
    </el-dialog>
  </div>
</template>

<script>
export default {
  name: 'UserManage',

  data () {
    return {
      users: [],
      loading: false,
      creating: false,
      savingPassword: false,
      passwordDialogVisible: false,
      selectedUser: null,
      newPassword: '',
      createForm: {
        username: '',
        password: '',
        role: 'user'
      }
    }
  },

  created () {
    this.loadUsers()
  },

  methods: {
    async loadUsers () {
      this.loading = true
      try {
        const resp = await this.$http.get('/users')
        const data = this.$unwrap(resp)
        this.users = Array.isArray(data) ? data : (data && data.items ? data.items : [])
      } finally {
        this.loading = false
      }
    },

    resetCreateForm () {
      this.createForm = {
        username: '',
        password: '',
        role: 'user'
      }
    },

    async createUser () {
      if (!this.createForm.username) {
        this.$msg.warning('请输入用户名')
        return
      }

      this.creating = true
      try {
        await this.$http.post('/users', {
          username: this.createForm.username,
          password: this.createForm.password || '123456',
          role: this.createForm.role
        })
        this.$msg.success('用户创建成功')
        this.resetCreateForm()
        await this.loadUsers()
      } finally {
        this.creating = false
      }
    },

    async updateRole (row) {
      try {
        await this.$http.put(`/users/${row.id}`, { role: row.role })
        this.$msg.success('角色已更新')
      } finally {
        await this.loadUsers()
      }
    },

    openResetPassword (row) {
      this.selectedUser = row
      this.newPassword = ''
      this.passwordDialogVisible = true
    },

    async resetPassword () {
      if (!this.selectedUser) return
      if (!this.newPassword || this.newPassword.length < 6) {
        this.$msg.warning('新密码至少 6 位')
        return
      }

      this.savingPassword = true
      try {
        await this.$http.put(`/users/${this.selectedUser.id}`, {
          password: this.newPassword
        })
        this.$msg.success('密码已重置')
        this.passwordDialogVisible = false
      } finally {
        this.savingPassword = false
      }
    },

    async deleteUser (row) {
      try {
        await this.$confirm(`确认删除用户「${row.username}」吗？`, '提示', {
          type: 'warning'
        })
        await this.$http.delete(`/users/${row.id}`)
        this.$msg.success('用户已删除')
        await this.loadUsers()
      } catch (e) {
        if (e !== 'cancel' && e !== 'close') {
          this.$msg.error('删除用户失败')
        }
      }
    }
  }
}
</script>

<style scoped>
.card-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
</style>
