<template>
  <div>
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>系统管理</el-breadcrumb-item>
      <el-breadcrumb-item>操作日志</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header">日志筛选</div>
      <el-form :inline="true" label-width="80px">
        <el-form-item label="关键词">
          <el-input
            v-model="keyword"
            clearable
            prefix-icon="el-icon-search"
            placeholder="搜索用户/路径/动作"
            style="width: 260px"
            @keyup.enter.native="loadLogs"
          ></el-input>
        </el-form-item>
        <el-form-item label="模块">
          <el-input
            v-model="module"
            clearable
            placeholder="例如 auth、eeg、music"
            style="width: 200px"
            @keyup.enter.native="loadLogs"
          ></el-input>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" icon="el-icon-search" :loading="loading" @click="loadLogs">查询</el-button>
          <el-button @click="resetFilter">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <span>操作日志</span>
        <el-tag type="info">最近 200 条</el-tag>
      </div>

      <el-table :data="logs" border stripe v-loading="loading">
        <el-table-column type="index" label="序号" width="70"></el-table-column>
        <el-table-column prop="username" label="用户" width="110" show-overflow-tooltip></el-table-column>
        <el-table-column prop="role" label="角色" width="110"></el-table-column>
        <el-table-column prop="module" label="模块" width="120"></el-table-column>
        <el-table-column prop="action" label="动作" width="120" show-overflow-tooltip></el-table-column>
        <el-table-column prop="method" label="方法" width="80"></el-table-column>
        <el-table-column prop="path" label="路径" min-width="220" show-overflow-tooltip></el-table-column>
        <el-table-column prop="status_code" label="状态码" width="90"></el-table-column>
        <el-table-column prop="ip" label="IP" width="130"></el-table-column>
        <el-table-column prop="created_at" label="时间" min-width="170" show-overflow-tooltip></el-table-column>
      </el-table>

      <el-empty v-if="!loading && logs.length === 0" description="暂无操作日志"></el-empty>
    </el-card>
  </div>
</template>

<script>
export default {
  name: 'OperationLog',

  data () {
    return {
      logs: [],
      keyword: '',
      module: '',
      loading: false
    }
  },

  created () {
    this.loadLogs()
  },

  methods: {
    async loadLogs () {
      this.loading = true
      try {
        const resp = await this.$http.get('/audit/logs', {
          params: {
            keyword: this.keyword,
            module: this.module,
            limit: 200
          }
        })
        const data = this.$unwrap(resp)
        this.logs = Array.isArray(data) ? data : []
      } finally {
        this.loading = false
      }
    },

    resetFilter () {
      this.keyword = ''
      this.module = ''
      this.loadLogs()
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
