<template>
  <div class="data-list-page">
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>数据列表</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <div>
          <div class="card-title">EEG 数据列表</div>
          <div class="card-subtitle">
            统一管理已上传 EEG 数据，可编辑元信息、删除数据、跳转到数据可视化区域。
          </div>
        </div>

        <div class="header-actions">
          <el-button icon="el-icon-refresh" :loading="loading" @click="loadDatasets">
            刷新
          </el-button>
          <el-button v-if="canUpload" type="primary" icon="el-icon-upload" @click="goUpload">
            上传新数据
          </el-button>
        </div>
      </div>

      <div class="filter-bar">
        <el-input
          v-model="keyword"
          clearable
          prefix-icon="el-icon-search"
          placeholder="搜索文件名、被试编号、Session、说明"
          class="search-input"
        />

        <el-select v-model="typeFilter" clearable placeholder="数据类型" class="filter-select">
          <el-option label="原始波形" value="raw_wave"></el-option>
          <el-option label="科研验证数据" value="seed_extracted_features"></el-option>
          <el-option label="模型验证数据" value="seed_de_feature"></el-option>
          <el-option label="未知格式" value="unknown"></el-option>
        </el-select>

        <el-select v-model="statusFilter" clearable placeholder="状态" class="filter-select">
          <el-option label="uploaded" value="uploaded"></el-option>
          <el-option label="featured" value="featured"></el-option>
          <el-option label="quality_checked" value="quality_checked"></el-option>
          <el-option label="inferred" value="inferred"></el-option>
          <el-option label="quality_failed" value="quality_failed"></el-option>
        </el-select>
      </div>

      <el-table
        v-loading="loading"
        :data="filteredDatasets"
        stripe
        border
        class="data-table"
      >
        <el-table-column type="index" label="序号" width="80" fixed="left" :index="indexMethod" />

        <el-table-column prop="filename" label="文件名" min-width="230" show-overflow-tooltip />

        <el-table-column v-if="showOwnerColumn" prop="owner_name" label="上传用户" width="110" show-overflow-tooltip />
        <el-table-column prop="project_name" label="实验项目" width="140" show-overflow-tooltip />

        <el-table-column label="系统识别" width="145">
          <template slot-scope="scope">
            <el-tag :type="datasetTagType(scope.row.dataset_type)" size="mini">
              {{ scope.row.display_type || datasetTypeText(scope.row.dataset_type) }}
            </el-tag>
          </template>
        </el-table-column>

        <el-table-column prop="subject_code" label="被试编号" width="120" show-overflow-tooltip />
        <el-table-column prop="session_name" label="Session" width="120" show-overflow-tooltip />

        <el-table-column label="能力" width="210">
          <template slot-scope="scope">
            <div class="ability-tags">
              <el-tag v-if="scope.row.can_preview_wave" size="mini" type="success">波形</el-tag>
              <el-tag v-if="scope.row.can_extract_feature" size="mini" type="warning">特征</el-tag>
              <el-tag v-if="scope.row.can_infer" size="mini" type="primary">识别</el-tag>
              <el-tag v-if="scope.row.can_validate" size="mini" type="danger">验证</el-tag>
              <el-tag
                v-if="!scope.row.can_preview_wave && !scope.row.can_extract_feature && !scope.row.can_infer && !scope.row.can_validate"
                size="mini"
                type="info"
              >
                暂不可用
              </el-tag>
            </div>
          </template>
        </el-table-column>

        <el-table-column prop="status" label="状态" width="125" />

        <el-table-column prop="label_info" label="数据说明" min-width="170" show-overflow-tooltip />

        <el-table-column prop="created_at" label="上传时间" min-width="175" show-overflow-tooltip />

        <el-table-column v-if="canOperateData" label="操作" width="210" fixed="right">
          <template slot-scope="scope">
            <!--
              操作按钮采用 2×2 网格布局：
              第一行：可视化 / 编辑
              第二行：识别 / 删除
            -->
            <div class="action-grid">
              <el-button
                size="mini"
                type="primary"
                icon="el-icon-view"
                class="action-btn"
                @click="goVisual(scope.row)"
              >
                可视化
              </el-button>

              <el-button
                size="mini"
                icon="el-icon-edit"
                class="action-btn"
                @click="openEditDialog(scope.row)"
              >
                编辑
              </el-button>

              <el-button
                size="mini"
                type="warning"
                icon="el-icon-refresh"
                class="action-btn"
                @click="redetectRow(scope.row)"
              >
                识别
              </el-button>

              <el-button
                size="mini"
                type="danger"
                icon="el-icon-delete"
                class="action-btn"
                @click="deleteRow(scope.row)"
              >
                删除
              </el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>

      <div class="table-footer">
        共 {{ filteredDatasets.length }} 条，当前数据库最近返回 {{ datasets.length }} 条。
      </div>
    </el-card>

    <el-dialog
      title="编辑 EEG 数据信息"
      :visible.sync="editDialogVisible"
      width="520px"
      :close-on-click-modal="false"
    >
      <el-form :model="editForm" label-width="100px">
        <el-form-item label="文件名">
          <el-input v-model="editForm.filename" disabled />
        </el-form-item>

        <el-form-item label="被试编号">
          <el-input v-model="editForm.subject_code" placeholder="例如：S04、4.mat、jl_eeg1" />
        </el-form-item>

        <el-form-item label="Session">
          <el-select v-model="editForm.session_name" placeholder="请选择 session" style="width: 100%">
            <el-option label="session-1" value="session-1"></el-option>
            <el-option label="session-2" value="session-2"></el-option>
            <el-option label="session-3" value="session-3"></el-option>
          </el-select>
        </el-form-item>

        <el-form-item label="数据说明">
          <el-input
            v-model="editForm.label_info"
            type="textarea"
            :rows="3"
            placeholder="例如：SEED session1 的第4个被试；或用户自采原始 EEG。"
          />
        </el-form-item>

        <el-form-item v-if="canBindProject" label="实验项目">
          <el-select v-model="editForm.project_id" clearable filterable placeholder="可选：绑定到实验项目" style="width: 100%" @change="handleProjectChange">
            <el-option v-for="item in projects" :key="item.id" :label="projectLabel(item)" :value="item.id" />
          </el-select>
        </el-form-item>

        <el-form-item v-if="canBindProject" label="被试档案">
          <el-select v-model="editForm.subject_id" clearable filterable placeholder="可选：绑定项目被试" style="width: 100%">
            <el-option v-for="item in subjects" :key="item.id" :label="subjectLabel(item)" :value="item.id" />
          </el-select>
        </el-form-item>

        <el-form-item label="序号">
          <el-input v-model="editForm.row_index" disabled />
        </el-form-item>

        <el-alert
          title="数据类型、是否可验证、是否可波形预览等字段由系统自动识别，不建议手动编辑。识别错误时请点击表格中的“识别”按钮。"
          type="info"
          :closable="false"
        />
      </el-form>

      <div slot="footer">
        <el-button @click="editDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveEdit">
          保存
        </el-button>
      </div>
    </el-dialog>
  </div>
</template>

<script>
export default {
  name: 'EegDataList',

  data () {
    return {
      datasets: [],
      loading: false,
      saving: false,
      keyword: '',
      typeFilter: '',
      statusFilter: '',

      editDialogVisible: false,
      editForm: {
        id: null,
        row_index: '',
        filename: '',
        subject_code: '',
        session_name: '',
        label_info: '',
        project_id: '',
        subject_id: ''
      },
      projects: [],
      subjects: []
    }
  },

  computed: {
    currentRole () {
      const text = localStorage.getItem('user') || sessionStorage.getItem('user') || '{}'
      try {
        const user = JSON.parse(text) || {}
        const raw = String(user.role || user.role_key || user.role_label || 'user').trim()
        const map = {
          user: 'user',
          normal: 'user',
          '普通用户': 'user',
          researcher: 'researcher',
          research: 'researcher',
          '科研人员': 'researcher',
          admin: 'admin',
          administrator: 'admin',
          '管理员': 'admin'
        }
        return map[raw] || map[raw.toLowerCase()] || 'user'
      } catch (e) {
        return 'user'
      }
    },

    canUpload () {
      return ['user', 'researcher'].includes(this.currentRole)
    },

    canBindProject () {
      return ['researcher', 'admin'].includes(this.currentRole)
    },

    canOperateData () {
      return ['user', 'researcher', 'admin'].includes(this.currentRole)
    },

    showOwnerColumn () {
      return ['researcher', 'admin'].includes(this.currentRole)
    },

    filteredDatasets () {
      const kw = (this.keyword || '').trim().toLowerCase()

      return this.datasets.filter(item => {
        const matchKeyword = !kw || [
          item.filename,
          item.subject_code,
          item.session_name,
          item.label_info,
          item.display_type,
          item.dataset_type,
          item.status
        ].some(value => String(value || '').toLowerCase().includes(kw))

        const matchType = !this.typeFilter || item.dataset_type === this.typeFilter
        const matchStatus = !this.statusFilter || item.status === this.statusFilter

        return matchKeyword && matchType && matchStatus
      })
    }
  },

  mounted () {
    this.loadDatasets()
    if (this.canBindProject) {
      this.loadProjects()
      this.loadSubjects()
    }
  },

  methods: {
    /**
     * 表格显示用序号。
     * 这个序号只是前端展示顺序，不是数据库主键。
     */
    indexMethod (index) {
      return index + 1
    },

    /**
     * 编辑弹窗里显示当前数据在筛选结果中的序号。
     */
    findRowIndex (row) {
      const index = this.filteredDatasets.findIndex(item => item.id === row.id)
      return index >= 0 ? index + 1 : ''
    },

    projectLabel (item) {
      return item ? `${item.name || '未命名项目'}（${item.code || item.id}）` : ''
    },

    subjectLabel (item) {
      if (!item) return ''
      const projectText = item.project_name || item.project_names || ''
      return `${item.subject_code || item.id}${item.name ? '｜' + item.name : ''}${projectText ? '｜' + projectText : ''}`
    },

    async loadProjects () {
      try {
        const resp = await this.$http.get('/research/projects/options')
        const data = this.$unwrap(resp)
        this.projects = Array.isArray(data) ? data : []
      } catch (e) {
        this.projects = []
      }
    },

    async loadSubjects (projectId) {
      try {
        const url = projectId
          ? `/research/projects/${projectId}/subjects`
          : '/research/subjects'

        const resp = await this.$http.get(url)
        const data = this.$unwrap(resp)
        this.subjects = Array.isArray(data) ? data : []
      } catch (e) {
        this.subjects = []
      }
    },

    async handleProjectChange (projectId) {
      this.editForm.subject_id = ''
      await this.loadSubjects(projectId)
    },

    async loadDatasets () {
      this.loading = true

      try {
        const resp = await this.$http.get('/eeg/list')
        const data = this.$unwrap(resp)
        this.datasets = Array.isArray(data) ? data : []
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || 'EEG 数据列表加载失败')
      } finally {
        this.loading = false
      }
    },

    goUpload () {
      this.$router.push({ path: '/data/upload' })
    },

    goVisual (row) {
      if (!row || !row.id) return

      this.$router.push({
        path: '/data/visual',
        query: {
          previewDatasetId: String(row.id),
          visualType: 'auto',
          scrollToVisual: '1'
        }
      })
    },

    async openEditDialog (row) {
      this.editForm = {
        id: row.id,
        row_index: this.findRowIndex(row),
        filename: row.filename || '',
        subject_code: row.subject_code || '',
        session_name: row.session_name || 'session-1',
        label_info: row.label_info || '',
        project_id: row.project_id || '',
        subject_id: row.subject_id || ''
      }

      // 普通用户只能编辑自己数据的基础信息，不需要加载科研被试列表。
      // 旧版这里会无条件请求 /research/subjects，普通用户没有 subject:manage 菜单时会触发 403，
      // 表现成“数据列表编辑没有权限”。
      if (this.canBindProject) {
        await this.loadSubjects(this.editForm.project_id)
      } else {
        this.subjects = []
      }
      this.editDialogVisible = true
    },

    async saveEdit () {
      if (!this.editForm.id) return

      this.saving = true

      try {
        const payload = {
          subject_code: this.editForm.subject_code,
          session_name: this.editForm.session_name,
          label_info: this.editForm.label_info
        }

        // 普通用户只编辑个人数据基础信息，不传 project_id/subject_id，避免被后端判定为项目绑定越权。
        if (this.canBindProject) {
          payload.project_id = this.editForm.project_id || null
          payload.subject_id = this.editForm.subject_id || null
        }

        await this.$http.put(`/eeg/${this.editForm.id}`, payload)

        this.$msg.success('数据修改成功')
        this.editDialogVisible = false
        await this.loadDatasets()
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '数据修改失败')
      } finally {
        this.saving = false
      }
    },

    async redetectRow (row) {
      if (!row || !row.id) return

      try {
        await this.$confirm(
          `确定要重新识别 ${row.filename} 的数据类型吗？`,
          '重新识别',
          {
            confirmButtonText: '重新识别',
            cancelButtonText: '取消',
            type: 'warning'
          }
        )

        await this.$http.post(`/eeg/redetect/${row.id}`)
        this.$msg.success('数据类型已重新识别')
        await this.loadDatasets()
      } catch (e) {
        if (e === 'cancel' || e === 'close') return
        this.$msg.error(this.pickErrorMessage(e) || '重新识别失败')
      }
    },

    async deleteRow (row) {
      if (!row || !row.id) return

      try {
        await this.$confirm(
          `确定要删除数据 #${row.id}「${row.filename}」吗？删除后会同时清理相关质控、特征、情绪识别和干预记录。`,
          '删除确认',
          {
            confirmButtonText: '确定删除',
            cancelButtonText: '取消',
            type: 'error'
          }
        )

        await this.$http.delete(`/eeg/${row.id}`, {
          data: {
            delete_file: true
          }
        })

        this.$msg.success('数据删除成功')
        await this.loadDatasets()
      } catch (e) {
        if (e === 'cancel' || e === 'close') return
        this.$msg.error(this.pickErrorMessage(e) || '数据删除失败')
      }
    },

    datasetTypeText (type) {
      const map = {
        raw_wave: '原始波形',
        seed_extracted_features: '科研验证数据',
        seed_de_feature: '模型验证数据',
        unknown: '未知格式'
      }
      return map[type] || type || '未知格式'
    },

    datasetTagType (type) {
      const map = {
        raw_wave: 'success',
        seed_extracted_features: 'warning',
        seed_de_feature: 'primary',
        unknown: 'info'
      }
      return map[type] || 'info'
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
.data-list-page {
  width: 100%;
}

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

.header-actions {
  display: flex;
  gap: 10px;
}

.filter-bar {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}

.search-input {
  width: 360px;
}

.filter-select {
  width: 180px;
}

.data-table {
  width: 100%;
}

.ability-tags {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
}

.table-footer {
  margin-top: 12px;
  color: #8a94a6;
  font-size: 13px;
}

.action-grid {
  display: grid;
  grid-template-columns: repeat(2, 88px);
  grid-auto-rows: 34px;
  gap: 8px 8px;
  align-items: center;
  justify-content: center;
}

.action-grid .action-btn {
  width: 88px;
  margin: 0 !important;
  padding-left: 0;
  padding-right: 0;
  text-align: center;
}

/* Element UI 的按钮相邻时默认会加 margin-left，这里强制清掉，否则第二行会歪。 */
.action-grid .el-button + .el-button {
  margin-left: 0 !important;
}

@media (max-width: 900px) {
  .card-header-row {
    flex-direction: column;
    align-items: flex-start;
  }

  .search-input,
  .filter-select {
    width: 100%;
  }
}
</style>
