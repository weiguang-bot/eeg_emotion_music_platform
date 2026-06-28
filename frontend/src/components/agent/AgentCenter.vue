<template>
  <div>
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>智能助手</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header">知识问答与干预建议助手</div>
      <el-form label-width="100px">
        <el-form-item label="关联 EEG">
          <el-select v-model="datasetId" filterable clearable placeholder="可选，选择后问题会关联当前数据" style="width: 560px">
            <el-option v-for="item in datasets" :key="item.id" :label="datasetLabel(item)" :value="item.id"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item label="问题内容">
          <el-input type="textarea" :rows="5" v-model="question" placeholder="例如：根据当前情绪识别结果，应该选择什么类型的音乐？"></el-input>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="loading" @click="ask">提交问题</el-button>
          <el-button @click="question=''">清空</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card v-if="answer" class="page-card">
      <div slot="header">助手回答</div>
      <div class="answer-box">{{ answer }}</div>
    </el-card>
  </div>
</template>

<script>
export default {
  name: 'AgentCenter',
  data () { return { datasets: [], datasetId: '', question: '', answer: '', loading: false } },
  created () { this.loadDatasets() },
  methods: {
    datasetLabel (item) {
      const name = item.original_filename || item.filename || item.name || `数据 ${item.id}`
      return `${name}｜${item.subject || item.subject_id || '未知被试'}｜${item.status || 'uploaded'}`
    },
    async loadDatasets () {
      const resp = await this.$http.get('/eeg/list')
      const data = this.$unwrap(resp)
      this.datasets = Array.isArray(data) ? data : (data && data.items ? data.items : [])
    },
    async ask () {
      if (!this.question.trim()) return this.$msg.warning('请输入问题')
      this.loading = true
      try {
        const resp = await this.$http.post('/rag/ask', { question: this.question, dataset_id: this.datasetId || null })
        const data = this.$unwrap(resp)
        this.answer = data.answer || data.result || data.message || JSON.stringify(data, null, 2)
      } finally { this.loading = false }
    }
  }
}
</script>

<style scoped>
.answer-box { line-height: 1.9; white-space: pre-wrap; background: #f8fafc; padding: 16px; border-radius: 10px; color: #334155; }
</style>
