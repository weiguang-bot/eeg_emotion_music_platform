<template>
  <div>
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>科研管理</el-breadcrumb-item>
      <el-breadcrumb-item>科研报告</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <span>科研报告列表</span>
        <el-button icon="el-icon-refresh" :loading="loading" @click="loadReports">刷新</el-button>
      </div>

      <el-alert
        type="info"
        show-icon
        :closable="false"
        title="科研人员查看自己项目下报告，管理员查看全局报告元信息。"
      ></el-alert>

      <el-table :data="reports" border stripe v-loading="loading" class="report-table">
        <el-table-column type="index" label="序号" width="70"></el-table-column>
        <el-table-column prop="title" label="报告标题" min-width="220" show-overflow-tooltip></el-table-column>
        <el-table-column prop="dataset_filename" label="数据文件" min-width="180" show-overflow-tooltip></el-table-column>
        <el-table-column prop="project_id" label="项目ID" width="90"></el-table-column>
        <el-table-column prop="subject_code" label="被试编号" width="120" show-overflow-tooltip></el-table-column>
        <el-table-column prop="report_type" label="类型" width="140"></el-table-column>
        <el-table-column prop="created_at" label="时间" min-width="170" show-overflow-tooltip></el-table-column>
        <el-table-column label="操作" width="110" fixed="right">
          <template slot-scope="scope">
            <el-button size="mini" type="primary" icon="el-icon-download" @click="openDownload(scope.row.download_url)">
              下载
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-if="!loading && reports.length === 0" description="暂无科研报告"></el-empty>
    </el-card>
  </div>
</template>

<script>
export default {
  name: 'ResearchReports',

  data () {
    return {
      reports: [],
      loading: false
    }
  },

  created () {
    this.loadReports()
  },

  methods: {
    async loadReports () {
      this.loading = true
      try {
        const resp = await this.$http.get('/research/reports')
        const data = this.$unwrap(resp)
        this.reports = Array.isArray(data) ? data : []
      } finally {
        this.loading = false
      }
    },

    openDownload (url) {
      if (!url) {
        this.$msg.warning('当前报告没有可下载地址')
        return
      }

      const token = localStorage.getItem('token') || sessionStorage.getItem('token') || ''
      const joiner = url.indexOf('?') >= 0 ? '&' : '?'
      const downloadUrl = token ? `${url}${joiner}token=${encodeURIComponent(token)}` : url
      window.open(downloadUrl, '_blank')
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

.report-table {
  margin-top: 16px;
}
</style>
