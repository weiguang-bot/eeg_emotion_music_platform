<template>
  <div class="participation-page">
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>项目参与</el-breadcrumb-item>
      <el-breadcrumb-item>我的项目</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <div>
          <div class="card-title">我的项目参与</div>
          <div class="card-subtitle">
            普通用户可以申请加入科研项目、接受邀请、授权自己的 EEG 数据，并查看科研人员反馈。
          </div>
        </div>
        <el-button icon="el-icon-refresh" :loading="loading" @click="loadAll">刷新</el-button>
      </div>

      <el-tabs v-model="activeTab">
        <el-tab-pane label="可参与项目" name="available">
          <el-table :data="availableProjects" border stripe v-loading="loading">
            <el-table-column type="index" label="序号" width="70" />
            <el-table-column prop="name" label="项目名称" min-width="180" show-overflow-tooltip />
            <el-table-column prop="code" label="项目编号" width="150" show-overflow-tooltip />
            <el-table-column prop="owner_name" label="负责人" width="120" show-overflow-tooltip />
            <el-table-column prop="description" label="项目说明" min-width="220" show-overflow-tooltip />
            <el-table-column label="参与状态" width="130">
              <template slot-scope="scope">
                <el-tag :type="statusTagType(scope.row.participation_status)">
                  {{ statusText(scope.row.participation_status) || '未申请' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="130" fixed="right">
              <template slot-scope="scope">
                <el-button
                  v-if="scope.row.can_apply"
                  size="mini"
                  type="primary"
                  @click="openApplyDialog(scope.row)"
                >{{ scope.row.apply_button_text || '申请加入' }}</el-button>
                <el-button
                  v-else
                  size="mini"
                  disabled
                >{{ disabledApplyText(scope.row) }}</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="我的参与项目" name="mine">
          <el-table :data="myProjects" border stripe v-loading="loading">
            <el-table-column type="index" label="序号" width="70" />
            <el-table-column prop="project_name" label="项目名称" min-width="180" show-overflow-tooltip />
            <el-table-column prop="project_code" label="项目编号" width="140" show-overflow-tooltip />
            <el-table-column prop="subject_code" label="被试编号" width="130" show-overflow-tooltip />
            <el-table-column label="参与状态" width="120">
              <template slot-scope="scope">
                <el-tag :type="statusTagType(scope.row.status)">{{ statusText(scope.row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="授权状态" width="120">
              <template slot-scope="scope">
                <el-tag :type="scope.row.consent_status === 'agreed' ? 'success' : 'info'">
                  {{ consentText(scope.row.consent_status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="authorized_dataset_count" label="授权数据" width="100" />
            <el-table-column prop="feedback_count" label="反馈数" width="90" />
            <el-table-column prop="created_at" label="申请/邀请时间" width="170" show-overflow-tooltip />
            <el-table-column label="操作" width="280" fixed="right">
              <template slot-scope="scope">
                <el-button
                  v-if="scope.row.source === 'invite' && scope.row.status === 'pending'"
                  size="mini"
                  type="success"
                  @click="acceptInvite(scope.row)"
                >接受</el-button>
                <el-button
                  size="mini"
                  type="primary"
                  :disabled="scope.row.status !== 'approved'"
                  @click="openAuthorizeDialog(scope.row)"
                >数据授权</el-button>
                <el-button
                  size="mini"
                  type="danger"
                  :disabled="scope.row.status === 'withdrawn'"
                  @click="withdraw(scope.row)"
                >退出</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="项目反馈" name="feedbacks">
          <el-table :data="feedbacks" border stripe v-loading="loading">
            <el-table-column type="index" label="序号" width="70" />
            <el-table-column prop="project_name" label="项目名称" width="170" show-overflow-tooltip />
            <el-table-column prop="feedback_type" label="反馈类型" width="120" />
            <el-table-column prop="title" label="标题" min-width="180" show-overflow-tooltip />
            <el-table-column prop="content" label="反馈内容" min-width="300" show-overflow-tooltip />
            <el-table-column prop="created_by_name" label="反馈人" width="110" />
            <el-table-column prop="created_at" label="反馈时间" width="170" show-overflow-tooltip />
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <el-dialog title="申请加入项目" :visible.sync="applyDialogVisible" width="560px" :close-on-click-modal="false">
      <el-form label-width="100px">
        <el-form-item label="项目名称">
          <el-input :value="selectedProject ? selectedProject.name : ''" disabled />
        </el-form-item>
        <el-form-item label="申请说明">
          <el-input v-model="applyForm.apply_reason" type="textarea" :rows="4" placeholder="说明申请原因，便于科研人员审核" />
        </el-form-item>
        <el-form-item label="授权范围">
          <el-select v-model="applyForm.data_scope" style="width: 100%">
            <el-option label="仅本项目上传数据" value="project_only" />
            <el-option label="可选择历史数据授权" value="selected_history" />
            <el-option label="未来上传到项目的数据" value="future_project" />
          </el-select>
        </el-form-item>
      </el-form>
      <div slot="footer">
        <el-button @click="applyDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitApply">提交申请</el-button>
      </div>
    </el-dialog>

    <el-dialog
      :title="currentParticipation ? `数据授权：${currentParticipation.project_name}` : '数据授权'"
      :visible.sync="authDialogVisible"
      width="920px"
      :close-on-click-modal="false"
    >
      <el-alert
        title="只会把你勾选的数据授权给该项目。撤回授权后，科研人员不能再通过项目授权数据入口查看该数据。"
        type="info"
        :closable="false"
        class="dialog-alert"
      />
      <el-table :data="authDatasets" border stripe v-loading="authLoading" @selection-change="handleDatasetSelectionChange">
        <el-table-column type="selection" width="55" :selectable="datasetSelectable" />
        <el-table-column prop="filename" label="文件名" min-width="220" show-overflow-tooltip />
        <el-table-column prop="subject_code" label="被试编号" width="120" />
        <el-table-column prop="session_name" label="Session" width="110" />
        <el-table-column prop="display_type" label="数据类型" width="140" show-overflow-tooltip />
        <el-table-column label="授权状态" width="120">
          <template slot-scope="scope">
            <el-tag v-if="scope.row.authorized" type="success" size="mini">已授权</el-tag>
            <el-tag v-else type="info" size="mini">未授权</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="100">
          <template slot-scope="scope">
            <el-button
              v-if="scope.row.authorized"
              size="mini"
              type="danger"
              @click="revokeAuthorization(scope.row)"
            >撤回</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div slot="footer">
        <el-button @click="authDialogVisible = false">关闭</el-button>
        <el-button type="primary" :loading="saving" @click="saveAuthorizations">授权所选数据</el-button>
      </div>
    </el-dialog>
  </div>
</template>

<script>
export default {
  name: 'UserProjectCenter',

  data () {
    return {
      activeTab: 'available',
      availableProjects: [],
      myProjects: [],
      feedbacks: [],
      loading: false,
      saving: false,

      applyDialogVisible: false,
      selectedProject: null,
      applyForm: {
        apply_reason: '',
        data_scope: 'project_only'
      },

      authDialogVisible: false,
      authLoading: false,
      currentParticipation: null,
      authDatasets: [],
      selectedDatasetIds: []
    }
  },

  created () {
    this.loadAll()
  },

  methods: {
    async loadAll () {
      this.loading = true
      try {
        await Promise.all([
          this.loadAvailableProjects(),
          this.loadMyProjects(),
          this.loadFeedbacks()
        ])
      } finally {
        this.loading = false
      }
    },

    async loadAvailableProjects () {
      try {
        const resp = await this.$http.get('/participation/available-projects')
        const data = this.$unwrap(resp)
        this.availableProjects = Array.isArray(data) ? data : []
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '可参与项目加载失败')
      }
    },

    async loadMyProjects () {
      try {
        const resp = await this.$http.get('/participation/my-projects')
        const data = this.$unwrap(resp)
        this.myProjects = Array.isArray(data) ? data : []
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '我的参与项目加载失败')
      }
    },

    async loadFeedbacks () {
      try {
        const resp = await this.$http.get('/participation/my-feedbacks')
        const data = this.$unwrap(resp)
        this.feedbacks = Array.isArray(data) ? data : []
      } catch (e) {
        this.feedbacks = []
      }
    },

    openApplyDialog (row) {
      this.selectedProject = row
      this.applyForm = {
        apply_reason: '',
        data_scope: 'project_only'
      }
      this.applyDialogVisible = true
    },

    async submitApply () {
      if (!this.selectedProject) return
      this.saving = true
      try {
        await this.$http.post(`/participation/projects/${this.selectedProject.id}/apply`, this.applyForm)
        this.$msg.success('申请已提交')
        this.applyDialogVisible = false
        await this.loadAll()
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '申请提交失败')
      } finally {
        this.saving = false
      }
    },

    async acceptInvite (row) {
      try {
        await this.$confirm(`确定接受项目「${row.project_name}」邀请吗？`, '接受邀请', { type: 'success' })
        await this.$http.post(`/participation/${row.id}/accept`)
        this.$msg.success('已接受邀请')
        await this.loadAll()
      } catch (e) {
        if (e !== 'cancel' && e !== 'close') this.$msg.error(this.pickErrorMessage(e) || '接受邀请失败')
      }
    },

    async withdraw (row) {
      try {
        await this.$confirm(`确定退出项目「${row.project_name}」并撤回授权吗？`, '退出项目', { type: 'warning' })
        await this.$http.post(`/participation/${row.id}/withdraw`)
        this.$msg.success('已退出项目')
        await this.loadAll()
      } catch (e) {
        if (e !== 'cancel' && e !== 'close') this.$msg.error(this.pickErrorMessage(e) || '退出项目失败')
      }
    },

    async openAuthorizeDialog (row) {
      this.currentParticipation = row
      this.selectedDatasetIds = []
      this.authDialogVisible = true
      await this.loadAuthDatasets(row.id)
    },

    async loadAuthDatasets (participationId) {
      this.authLoading = true
      try {
        const resp = await this.$http.get(`/participation/${participationId}/datasets`)
        const data = this.$unwrap(resp)
        this.authDatasets = Array.isArray(data) ? data : []
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '可授权数据加载失败')
      } finally {
        this.authLoading = false
      }
    },

    datasetSelectable (row) {
      return !row.authorized
    },

    handleDatasetSelectionChange (rows) {
      this.selectedDatasetIds = rows.map(item => item.id || item.dataset_id)
    },

    async saveAuthorizations () {
      if (!this.currentParticipation) return
      if (!this.selectedDatasetIds.length) {
        this.$msg.warning('请先选择要授权的数据')
        return
      }
      this.saving = true
      try {
        await this.$http.post(`/participation/${this.currentParticipation.id}/datasets/authorize`, {
          dataset_ids: this.selectedDatasetIds,
          auth_scope: 'all'
        })
        this.$msg.success('数据授权已保存')
        await this.loadAuthDatasets(this.currentParticipation.id)
        await this.loadMyProjects()
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '数据授权失败')
      } finally {
        this.saving = false
      }
    },

    async revokeAuthorization (row) {
      if (!row.authorization_id) return
      try {
        await this.$confirm(`确定撤回数据「${row.filename}」的授权吗？`, '撤回授权', { type: 'warning' })
        await this.$http.post(`/participation/authorizations/${row.authorization_id}/revoke`)
        this.$msg.success('授权已撤回')
        await this.loadAuthDatasets(this.currentParticipation.id)
        await this.loadMyProjects()
      } catch (e) {
        if (e !== 'cancel' && e !== 'close') this.$msg.error(this.pickErrorMessage(e) || '撤回授权失败')
      }
    },

    disabledApplyText (row) {
      if (!row || !row.participation_status) return '已处理'
      if (row.participation_source === 'invite' && row.participation_status === 'pending') return '待确认邀请'
      if (row.participation_status === 'pending') return '待审核'
      if (row.participation_status === 'approved') return '已加入'
      return '已处理'
    },

    statusText (status) {
      const map = {
        pending: '待审核',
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
      if (!e || !e.response || !e.response.data) return ''
      const data = e.response.data
      return data.message || data.msg || data.error || ''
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

.dialog-alert {
  margin-bottom: 14px;
}
</style>
