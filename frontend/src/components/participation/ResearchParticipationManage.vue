<template>
  <div class="research-participation-page">
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>科研管理</el-breadcrumb-item>
      <el-breadcrumb-item>项目参与审核</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header">选择实验项目</div>
      <el-form :inline="true" label-width="90px">
        <el-form-item label="实验项目">
          <el-select
            v-model="projectId"
            filterable
            clearable
            placeholder="请选择实验项目"
            style="width: 360px"
            @change="handleProjectChange"
          >
            <el-option v-for="item in projects" :key="item.id" :label="projectLabel(item)" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button icon="el-icon-refresh" :loading="loading" @click="loadCurrentProjectData">刷新</el-button>
          <el-button type="primary" icon="el-icon-plus" :disabled="!projectId" @click="openInviteDialog">邀请用户</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <div>
          <div class="card-title">项目参与审核</div>
          <div class="card-subtitle">
            待处理列表同时显示普通用户申请和科研人员邀请。点击“通过”会直接加入项目，点击“拒绝”会拒绝申请或取消邀请。
          </div>
        </div>
        <el-tag type="info">{{ participants.length }} 条记录</el-tag>
      </div>

      <el-tabs v-model="activeTab">
        <el-tab-pane label="待处理申请/邀请" name="pending">
          <el-table :data="pendingParticipants" border stripe v-loading="loading">
            <el-table-column type="index" label="序号" width="70" />
            <el-table-column prop="username" label="用户" width="120" show-overflow-tooltip />
            <el-table-column prop="subject_code" label="被试编号" width="140" show-overflow-tooltip />
            <el-table-column label="来源" width="90">
              <template slot-scope="scope">
                <el-tag size="mini" :type="scope.row.source === 'invite' ? 'info' : 'warning'">
                  {{ sourceText(scope.row.source) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template slot-scope="scope">
                <el-tag :type="statusTagType(scope.row.status)">{{ statusText(scope.row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="apply_reason" label="申请/邀请说明" min-width="240" show-overflow-tooltip />
            <el-table-column prop="created_at" label="提交时间" width="170" show-overflow-tooltip />
            <el-table-column label="操作" width="210" fixed="right">
              <template slot-scope="scope">
                <el-button
                  size="mini"
                  type="success"
                  :loading="savingId === scope.row.id && savingAction === 'approve'"
                  :disabled="savingId !== null"
                  @click.stop="review(scope.row, 'approve')"
                >通过</el-button>
                <el-button
                  size="mini"
                  type="danger"
                  plain
                  :loading="savingId === scope.row.id && savingAction === 'reject'"
                  :disabled="savingId !== null"
                  @click.stop="review(scope.row, 'reject')"
                >拒绝</el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-empty v-if="!loading && pendingParticipants.length === 0" description="暂无待处理申请或邀请" />
        </el-tab-pane>

        <el-tab-pane label="全部参与记录" name="all">
          <el-table :data="participants" border stripe v-loading="loading">
            <el-table-column type="index" label="序号" width="70" />
            <el-table-column prop="username" label="用户" width="120" show-overflow-tooltip />
            <el-table-column prop="subject_code" label="被试编号" width="140" show-overflow-tooltip />
            <el-table-column label="来源" width="90">
              <template slot-scope="scope">
                {{ sourceText(scope.row.source) }}
              </template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template slot-scope="scope">
                <el-tag :type="statusTagType(scope.row.status)">{{ statusText(scope.row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="授权" width="110">
              <template slot-scope="scope">
                <el-tag :type="scope.row.consent_status === 'agreed' ? 'success' : 'info'">
                  {{ consentText(scope.row.consent_status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="authorized_dataset_count" label="授权数据" width="100" />
            <el-table-column prop="apply_reason" label="申请/邀请说明" min-width="220" show-overflow-tooltip />
            <el-table-column prop="review_comment" label="审核备注" min-width="180" show-overflow-tooltip />
            <el-table-column prop="created_at" label="提交时间" width="170" show-overflow-tooltip />
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <el-dialog title="邀请普通用户加入项目" :visible.sync="inviteDialogVisible" width="560px" :close-on-click-modal="false">
      <el-form label-width="100px">
        <el-form-item label="普通用户">
          <el-select v-model="inviteForm.user_id" filterable clearable placeholder="选择普通用户" style="width: 100%">
            <el-option v-for="item in users" :key="item.id" :label="item.username" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="邀请说明">
          <el-input v-model="inviteForm.message" type="textarea" :rows="4" placeholder="说明项目目的或参与要求" />
        </el-form-item>
      </el-form>
      <div slot="footer">
        <el-button @click="inviteDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitInvite">发送邀请</el-button>
      </div>
    </el-dialog>
  </div>
</template>

<script>
export default {
  name: 'ResearchParticipationManage',

  data () {
    return {
      projects: [],
      projectId: '',
      activeTab: 'pending',
      participants: [],
      users: [],
      loading: false,
      saving: false,
      savingId: null,
      savingAction: '',
      inviteDialogVisible: false,
      inviteForm: {
        user_id: '',
        message: ''
      }
    }
  },

  computed: {
    pendingParticipants () {
      return this.participants.filter(item => item && item.status === 'pending')
    }
  },

  created () {
    this.loadProjects()
    this.loadUsers()
  },

  methods: {
    async loadProjects () {
      try {
        const resp = await this.$http.get('/research/projects/options')
        const data = this.$unwrap(resp)
        this.projects = Array.isArray(data) ? data.filter(item => item.status !== 'deleted' && item.status !== 'archived') : []
        if (!this.projectId && this.projects.length) {
          this.projectId = this.projects[0].id
          await this.loadCurrentProjectData()
        }
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '项目列表加载失败')
      }
    },

    async loadUsers () {
      try {
        const resp = await this.$http.get('/participation/users/options')
        const data = this.$unwrap(resp)
        this.users = Array.isArray(data) ? data : []
      } catch (e) {
        this.users = []
      }
    },

    async handleProjectChange () {
      await this.loadCurrentProjectData()
    },

    async loadCurrentProjectData () {
      if (!this.projectId) {
        this.participants = []
        return
      }
      this.loading = true
      try {
        await this.loadParticipants()
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '项目参与记录加载失败')
      } finally {
        this.loading = false
      }
    },

    async loadParticipants () {
      const resp = await this.$http.get(`/participation/projects/${this.projectId}/participants`)
      const data = this.$unwrap(resp)
      this.participants = Array.isArray(data) ? data : []
    },

    openInviteDialog () {
      this.inviteForm = { user_id: '', message: '' }
      this.inviteDialogVisible = true
    },

    async submitInvite () {
      if (!this.projectId || !this.inviteForm.user_id) {
        this.$msg.warning('请选择项目和普通用户')
        return
      }
      this.saving = true
      try {
        await this.$http.post(`/participation/projects/${this.projectId}/invite`, this.inviteForm)
        this.$msg.success('邀请已发送')
        this.inviteDialogVisible = false
        await this.loadParticipants()
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '邀请失败')
      } finally {
        this.saving = false
      }
    },

    async review (row, action) {
      const id = row && (row.id || row.participation_id)
      if (!id) {
        this.$msg.error('参与记录 ID 为空，无法审核')
        return
      }

      const isApprove = action === 'approve'
      const title = isApprove ? '确认通过' : '确认拒绝'
      const message = isApprove
        ? `确定通过用户「${row.username || ''}」的项目参与记录吗？`
        : `确定拒绝用户「${row.username || ''}」的项目参与记录吗？`

      try {
        await this.$confirm(message, title, { type: isApprove ? 'success' : 'warning' })
      } catch (e) {
        return
      }

      this.savingId = id
      this.savingAction = action
      try {
        const resp = await this.$http.post(`/participation/${id}/${action}`, {
          review_comment: isApprove ? '审核通过' : '审核拒绝'
        })
        const updated = this.$unwrap(resp)
        this.applyLocalUpdate(id, updated, action)
        this.$msg.success(isApprove ? '已通过' : '已拒绝')
        this.loadParticipants().catch(() => {})
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || (isApprove ? '通过失败' : '拒绝失败'))
      } finally {
        this.savingId = null
        this.savingAction = ''
      }
    },

    applyLocalUpdate (id, updated, action) {
      const nextStatus = action === 'approve' ? 'approved' : 'rejected'
      const nextConsent = action === 'approve' ? 'agreed' : 'revoked'
      this.participants = this.participants.map(item => {
        if (String(item.id) !== String(id)) return item
        return Object.assign({}, item, updated || {}, {
          status: (updated && updated.status) || nextStatus,
          consent_status: (updated && updated.consent_status) || nextConsent
        })
      })
    },

    projectLabel (item) {
      return item ? `${item.name || '未命名项目'}（${item.code || item.id}）` : ''
    },

    sourceText (source) {
      return source === 'invite' ? '邀请' : '申请'
    },

    statusText (status) {
      const map = {
        pending: '待处理',
        approved: '已加入',
        rejected: '已拒绝',
        withdrawn: '已退出'
      }
      return map[status] || status || ''
    },

    statusTagType (status) {
      const map = {
        pending: 'warning',
        approved: 'success',
        rejected: 'danger',
        withdrawn: 'info'
      }
      return map[status] || 'info'
    },

    consentText (status) {
      const map = {
        pending: '待确认',
        agreed: '已同意',
        revoked: '已撤回'
      }
      return map[status] || status || '-'
    },

    pickErrorMessage (e) {
      if (!e) return ''
      if (e.response && e.response.data) {
        const data = e.response.data
        return data.message || data.msg || data.error || ''
      }
      return e.message || ''
    }
  }
}
</script>

<style scoped>
.page-card {
  margin-top: 18px;
  border-radius: 14px;
}

.card-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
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
  line-height: 1.5;
}
</style>
