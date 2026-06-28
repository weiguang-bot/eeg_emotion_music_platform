<template>
  <div>
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>科研批处理</el-breadcrumb-item>
      <el-breadcrumb-item>批量情绪识别</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header">选择待识别 EEG 数据</div>
      <el-form label-width="120px">
        <el-form-item label="特征处理策略">
          <el-checkbox v-model="forceExtractFeature">重新提取特征后再识别</el-checkbox>
        </el-form-item>
        <el-form-item label="数据筛选">
          <el-input
            v-model="keyword"
            clearable
            prefix-icon="el-icon-search"
            placeholder="搜索文件名、项目或被试"
            style="width: 320px"
            @keyup.enter.native="filterDatasets"
          ></el-input>
          <el-button type="primary" icon="el-icon-search" @click="filterDatasets">筛选</el-button>
          <el-button icon="el-icon-refresh" @click="loadDatasets">刷新数据</el-button>
          <el-button type="success" icon="el-icon-cpu" :loading="running" @click="runBatchEmotion">
            批量情绪识别
          </el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <span>数据列表</span>
        <el-tag type="info">已选择 {{ selectedIds.length }} 条</el-tag>
      </div>

      <el-table
        :data="filteredDatasets"
        border
        stripe
        v-loading="loading"
        @selection-change="handleSelectionChange"
      >
        <el-table-column type="selection" width="55"></el-table-column>
        <el-table-column type="index" label="序号" width="70"></el-table-column>
        <el-table-column prop="filename" label="文件名" min-width="220" show-overflow-tooltip></el-table-column>
        <el-table-column prop="project_name" label="实验项目" min-width="160" show-overflow-tooltip></el-table-column>
        <el-table-column prop="subject_code" label="被试编号" width="120" show-overflow-tooltip></el-table-column>
        <el-table-column prop="session_name" label="Session" width="120" show-overflow-tooltip></el-table-column>
        <el-table-column prop="status" label="状态" width="120"></el-table-column>
        <el-table-column prop="created_at" label="上传时间" min-width="170" show-overflow-tooltip></el-table-column>
      </el-table>

      <el-empty v-if="!loading && filteredDatasets.length === 0" description="暂无可识别数据"></el-empty>
    </el-card>

    <el-card v-if="results.length" class="page-card">
      <div slot="header">批量识别结果</div>
      <el-table :data="results" border stripe>
        <el-table-column prop="dataset_id" label="数据ID" width="100"></el-table-column>
        <el-table-column label="状态" width="100">
          <template slot-scope="scope">
            <el-tag :type="scope.row.success ? 'success' : 'danger'">
              {{ scope.row.success ? '成功' : '失败' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="emotion_label" label="情绪标签" width="130"></el-table-column>
        <el-table-column prop="confidence" label="置信度" width="110"></el-table-column>
        <el-table-column label="特征处理" width="120">
          <template slot-scope="scope">
            {{ scope.row.feature_created_on_the_fly ? '已新建特征' : '复用特征' }}
          </template>
        </el-table-column>
        <el-table-column prop="message" label="说明" min-width="260" show-overflow-tooltip></el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script>
export default {
  name: 'BatchEmotion',

  data () {
    return {
      datasets: [],
      filteredDatasets: [],
      selectedIds: [],
      results: [],
      keyword: '',
      loading: false,
      running: false,
      forceExtractFeature: false
    }
  },

  created () {
    this.loadDatasets()
  },

  methods: {
    async loadDatasets () {
      this.loading = true
      try {
        const resp = await this.$http.get('/research/datasets')
        const data = this.$unwrap(resp)
        this.datasets = Array.isArray(data) ? data : []
        this.filteredDatasets = this.datasets
      } finally {
        this.loading = false
      }
    },

    filterDatasets () {
      const key = this.keyword.trim().toLowerCase()
      if (!key) {
        this.filteredDatasets = this.datasets
        return
      }

      this.filteredDatasets = this.datasets.filter((item) => {
        const text = [
          item.filename,
          item.project_name,
          item.subject_code,
          item.session_name,
          item.status
        ].join(' ').toLowerCase()
        return text.indexOf(key) >= 0
      })
    },

    handleSelectionChange (rows) {
      this.selectedIds = rows.map(item => item.id)
    },

    async runBatchEmotion () {
      if (!this.selectedIds.length) {
        this.$msg.warning('请选择需要识别的数据')
        return
      }

      this.running = true
      try {
        const resp = await this.$http.post('/emotion/batch-infer', {
          dataset_ids: this.selectedIds,
          force_extract_feature: this.forceExtractFeature
        })
        const data = this.$unwrap(resp)
        this.results = data && data.items ? data.items : []
        this.$msg.success('批量情绪识别完成')
        await this.loadDatasets()
      } finally {
        this.running = false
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
