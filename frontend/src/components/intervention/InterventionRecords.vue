<template>
  <div>
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>个人记录</el-breadcrumb-item>
      <el-breadcrumb-item>干预记录</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <span>音乐干预记录</span>
        <el-button icon="el-icon-refresh" :loading="loading" @click="loadRecords">刷新</el-button>
      </div>

      <el-alert
        type="info"
        show-icon
        :closable="false"
        title="普通用户和科研人员查看自己的干预记录；管理员查看全系统干预元信息。"
      ></el-alert>

      <el-table :data="records" border stripe v-loading="loading" class="record-table">
        <el-table-column type="index" label="序号" width="70"></el-table-column>
        <el-table-column prop="username" label="用户" width="110" show-overflow-tooltip></el-table-column>
        <el-table-column prop="dataset_filename" label="数据文件" min-width="180" show-overflow-tooltip></el-table-column>
        <el-table-column prop="emotion_label" label="识别情绪" width="120"></el-table-column>
        <el-table-column prop="confidence" label="置信度" width="100"></el-table-column>
        <el-table-column prop="plan_name" label="干预方案" width="150" show-overflow-tooltip></el-table-column>
        <el-table-column prop="track_names" label="推荐音乐" min-width="220" show-overflow-tooltip></el-table-column>
        <el-table-column prop="duration_minutes" label="时长/分钟" width="100"></el-table-column>
        <el-table-column prop="before_score" label="干预前" width="90"></el-table-column>
        <el-table-column prop="after_score" label="干预后" width="90"></el-table-column>
        <el-table-column prop="created_at" label="时间" min-width="170" show-overflow-tooltip></el-table-column>
      </el-table>

      <el-empty v-if="!loading && records.length === 0" description="暂无干预记录"></el-empty>
    </el-card>
  </div>
</template>

<script>
export default {
  name: 'InterventionRecords',

  data () {
    return {
      records: [],
      loading: false
    }
  },

  created () {
    this.loadRecords()
  },

  methods: {
    async loadRecords () {
      this.loading = true
      try {
        const resp = await this.$http.get('/interventions/list', {
          params: { limit: 200 }
        })
        const data = this.$unwrap(resp)
        this.records = Array.isArray(data) ? data : []
      } finally {
        this.loading = false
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

.record-table {
  margin-top: 16px;
}
</style>
