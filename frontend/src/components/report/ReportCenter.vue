<template>
  <div>
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>报告中心</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card report-generate-card">
      <div slot="header" class="card-header-row">
        <div>
          <div class="card-title">生成 EEG 情绪音乐干预报告</div>
          <div class="card-subtitle">
            选择 EEG 数据后，系统会整合最近一次质控结果和情绪识别结果，生成干预参考报告。
          </div>
        </div>
        <el-tag type="info">Report Center</el-tag>
      </div>

      <div class="page-toolbar">
        <el-select
          v-model="datasetId"
          filterable
          placeholder="请选择 EEG 数据"
          class="dataset-select"
        >
          <el-option
            v-for="item in datasets"
            :key="item.id"
            :label="datasetLabel(item)"
            :value="item.id"
          />
        </el-select>

        <el-button type="primary" :loading="loading" icon="el-icon-document" @click="generateReport">
          生成报告
        </el-button>

        <el-button icon="el-icon-refresh" @click="loadReports">
          刷新报告列表
        </el-button>
      </div>

      <el-alert
        type="info"
        show-icon
        :closable="false"
        class="report-alert"
        title="报告内容来自该 EEG 数据最近一次质量评估和情绪识别结果。如果没有质控或识别记录，报告中会显示为空。"
      />
    </el-card>

    <el-card v-if="reportResult" class="page-card">
      <div slot="header" class="card-header-row">
        <div>最新报告结果</div>
        <div>
          <el-button
            v-if="reportResult.download_url"
            size="mini"
            type="primary"
            icon="el-icon-download"
            @click="openDownload(reportResult.download_url)"
          >
            下载报告
          </el-button>
        </div>
      </div>

      <el-descriptions :column="2" border size="small" class="report-summary">
        <el-descriptions-item label="报告ID">
          {{ reportResult.report_id || '-' }}
        </el-descriptions-item>
        <el-descriptions-item label="文件路径">
          {{ reportResult.file_path || '-' }}
        </el-descriptions-item>
        <el-descriptions-item label="数据文件">
          {{ reportContent.dataset && reportContent.dataset.filename ? reportContent.dataset.filename : '-' }}
        </el-descriptions-item>
        <el-descriptions-item label="识别情绪">
          {{ reportContent.emotion && reportContent.emotion.label ? reportContent.emotion.label : '暂无' }}
        </el-descriptions-item>
        <el-descriptions-item label="质控评分">
          {{ reportContent.quality && reportContent.quality.score !== null ? reportContent.quality.score : '暂无' }}
        </el-descriptions-item>
        <el-descriptions-item label="结论">
          {{ reportContent.conclusion || '-' }}
        </el-descriptions-item>
      </el-descriptions>

      <el-collapse class="json-collapse">
        <el-collapse-item title="查看完整报告 JSON" name="json">
          <pre class="json-box">{{ prettyReportResult }}</pre>
        </el-collapse-item>
      </el-collapse>
    </el-card>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <div>报告列表</div>
        <el-tag type="info">最近 100 条</el-tag>
      </div>

      <el-table :data="reports" border stripe v-loading="reportListLoading">
        <el-table-column type="index" label="序号" width="80" />
        <el-table-column label="标题" min-width="240" show-overflow-tooltip>
          <template slot-scope="scope">
            {{ scope.row.title || scope.row.report_name || '情绪评估报告' }}
          </template>
        </el-table-column>
        <el-table-column label="数据ID" width="100">
          <template slot-scope="scope">{{ scope.row.dataset_id || '-' }}</template>
        </el-table-column>
        <el-table-column label="时间" min-width="180">
          <template slot-scope="scope">{{ scope.row.created_at || scope.row.create_time || '-' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="160" fixed="right">
          <template slot-scope="scope">
            <el-button
              v-if="scope.row.download_url"
              size="mini"
              type="primary"
              icon="el-icon-download"
              @click="openDownload(scope.row.download_url)"
            >
              下载
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-if="!reportListLoading && reports.length === 0" description="暂无报告记录" />
    </el-card>
  </div>
</template>

<script>
export default {
  name: 'ReportCenter',

  data () {
    return {
      datasets: [],
      datasetId: '',
      loading: false,
      reportListLoading: false,
      reportResult: null,
      reports: []
    }
  },

  computed: {
    reportContent () {
      return this.reportResult && this.reportResult.content ? this.reportResult.content : {}
    },

    prettyReportResult () {
      try {
        return JSON.stringify(this.reportResult, null, 2)
      } catch (e) {
        return String(this.reportResult)
      }
    }
  },

  created () {
    this.loadDatasets()
    this.loadReports()
  },

  methods: {
    datasetLabel (item) {
      const name = item.original_filename || item.filename || item.name || `数据 ${item.id}`
      const subject = item.subject_code || item.subject || item.subject_id || '未知被试'
      const session = item.session_name || item.session || '未知Session'
      const status = item.status || 'uploaded'
      const type = item.display_type || item.dataset_type || '未知类型'
      return `${name}｜${type}｜${subject}｜${session}｜${status}`
    },

    async loadDatasets () {
      try {
        const resp = await this.$http.get('/eeg/list')
        const data = this.$unwrap(resp)
        this.datasets = Array.isArray(data) ? data : (data && data.items ? data.items : [])
      } catch (e) {
        this.datasets = []
        this.notifyError('EEG 数据列表加载失败')
      }
    },

    async generateReport () {
      if (!this.datasetId) {
        this.notifyWarning('请先选择 EEG 数据')
        return
      }

      this.loading = true

      try {
        const resp = await this.$http.post(`/reports/generate/${this.datasetId}`)
        this.reportResult = this.$unwrap(resp)
        this.notifySuccess('报告生成完成')
        await this.loadReports()
      } catch (e) {
        this.notifyError(this.pickErrorMessage(e) || '报告生成失败')
      } finally {
        this.loading = false
      }
    },

    async loadReports () {
      this.reportListLoading = true

      try {
        const resp = await this.$http.get('/reports/list')
        const data = this.$unwrap(resp)
        this.reports = Array.isArray(data) ? data : (data && data.items ? data.items : [])
      } catch (e) {
        this.reports = []
      } finally {
        this.reportListLoading = false
      }
    },

    openDownload (url) {
      if (!url) return
      const token = localStorage.getItem('token') || sessionStorage.getItem('token') || ''
      const joiner = url.indexOf('?') >= 0 ? '&' : '?'
      const finalUrl = token ? `${url}${joiner}token=${encodeURIComponent(token)}` : url
      window.open(finalUrl, '_blank')
    },

    pickErrorMessage (e) {
      if (!e || !e.response || !e.response.data) return ''
      const data = e.response.data
      return data.message || data.msg || data.error || ''
    },

    notifySuccess (message) {
      if (this.$okMsg) return this.$okMsg(message)
      if (this.$msg) return this.$msg.success(message)
      if (this.$message) return this.$message.success(message)
    },

    notifyWarning (message) {
      if (this.$msg) return this.$msg.warning(message)
      if (this.$message) return this.$message.warning(message)
    },

    notifyError (message) {
      if (this.$msg) return this.$msg.error(message)
      if (this.$message) return this.$message.error(message)
      console.error(message)
    }
  }
}
</script>

<style scoped>
.page-card {
  margin-top: 18px;
  border-radius: 14px;
}

.report-generate-card {
  background: linear-gradient(135deg, #ffffff, #f4f9ff);
}

.card-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.card-title {
  font-size: 17px;
  font-weight: 700;
  color: #1f2937;
}

.card-subtitle {
  margin-top: 5px;
  color: #8a94a6;
  font-size: 13px;
  line-height: 1.5;
}

.page-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.dataset-select {
  width: 640px;
  max-width: 100%;
}

.report-alert {
  margin-top: 14px;
}

.report-summary {
  margin-bottom: 14px;
}

.json-collapse {
  margin-top: 12px;
}

.json-box {
  padding: 14px;
  background: #0f172a;
  color: #dbeafe;
  border-radius: 8px;
  white-space: pre-wrap;
  max-height: 420px;
  overflow: auto;
  font-size: 12px;
}
</style>
