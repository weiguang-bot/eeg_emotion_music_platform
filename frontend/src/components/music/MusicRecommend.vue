<template>
  <div>
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>音乐干预</el-breadcrumb-item>
      <el-breadcrumb-item>情绪驱动推荐</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header">根据 EEG 情绪识别结果推荐音乐</div>
      <div class="page-toolbar">
        <el-select v-model="datasetId" filterable placeholder="请选择已经完成情绪识别的 EEG 数据" style="width: 560px">
          <el-option v-for="item in datasets" :key="item.id" :label="datasetLabel(item)" :value="item.id"></el-option>
        </el-select>
        <el-select v-model="limit" style="width: 120px">
          <el-option label="推荐 3 首" :value="3"></el-option>
          <el-option label="推荐 6 首" :value="6"></el-option>
          <el-option label="推荐 9 首" :value="9"></el-option>
        </el-select>
        <el-button type="primary" :loading="loading" @click="recommend">生成推荐</el-button>
        <el-button icon="el-icon-refresh" @click="loadDatasets">刷新 EEG 数据</el-button>
      </div>
      <el-alert type="info" show-icon :closable="false" title="系统会自动查该 EEG 数据最新 EmotionResult，再根据情绪标签、效价、唤醒度、风险等级和歌曲调节分数进行推荐。"></el-alert>
    </el-card>

    <el-card class="page-card" v-if="plan">
      <div slot="header">推荐策略</div>
      <el-descriptions :column="2" border>
        <el-descriptions-item label="策略名称">{{ plan.strategy_name }}</el-descriptions-item>
        <el-descriptions-item label="建议时长">{{ plan.duration_minutes }} 分钟</el-descriptions-item>
        <el-descriptions-item label="推荐目标" :span="2">{{ plan.target }}</el-descriptions-item>
        <el-descriptions-item label="当前情绪">{{ plan.emotion_context && plan.emotion_context.emotion_label }}</el-descriptions-item>
        <el-descriptions-item label="风险等级">{{ plan.emotion_context && plan.emotion_context.risk_level }}</el-descriptions-item>
        <el-descriptions-item label="Valence">{{ plan.emotion_context && plan.emotion_context.valence }}</el-descriptions-item>
        <el-descriptions-item label="Arousal">{{ plan.emotion_context && plan.emotion_context.arousal }}</el-descriptions-item>
      </el-descriptions>
      <div class="tag-row">
        <el-tag v-for="c in plan.preferred_categories" :key="c" type="success">{{ c }}</el-tag>
      </div>
    </el-card>

    <el-card class="page-card">
      <div slot="header">推荐歌曲</div>
      <el-empty v-if="tracks.length === 0" description="暂无推荐结果，请先选择 EEG 数据并生成推荐"></el-empty>
      <el-row :gutter="16" v-else>
        <el-col :span="8" v-for="track in tracks" :key="track.id" class="track-col">
          <el-card shadow="hover" class="music-card">
            <div class="music-title">{{ track.rank_order }}. {{ track.title }}</div>
            <div class="music-subtitle">{{ track.artist || '未知艺术家' }} · {{ track.final_category }}</div>
            <div class="score-line">推荐分数：<strong>{{ track.recommend_score }}</strong></div>
            <p class="recommend-reason">{{ track.recommend_reason }}</p>
            <audio class="audio-player" :src="fileUrl(track)" controls></audio>
          </el-card>
        </el-col>
      </el-row>
    </el-card>
  </div>
</template>

<script>
export default {
  name: 'MusicRecommend',
  data () {
    return { datasets: [], datasetId: '', limit: 6, loading: false, plan: null, tracks: [] }
  },
  created () { this.loadDatasets() },
  methods: {
    datasetLabel (item) {
      const name = item.original_filename || item.filename || item.name || `数据 ${item.id}`
      return `${name}｜${item.subject || item.subject_id || '未知被试'}｜${item.status || 'uploaded'}`
    },
    fileUrl (track) {
      const rawUrl = track.play_url || `/api/music/library/file/${track.id}`
      const token = localStorage.getItem('token') || sessionStorage.getItem('token') || ''
      const joiner = rawUrl.indexOf('?') >= 0 ? '&' : '?'
      return token ? `${rawUrl}${joiner}token=${encodeURIComponent(token)}` : rawUrl
    },
    async loadDatasets () {
      const resp = await this.$http.get('/eeg/list')
      const data = this.$unwrap(resp)
      this.datasets = Array.isArray(data) ? data : (data && data.items ? data.items : [])
    },
    async recommend () {
      if (!this.datasetId) return this.$msg.warning('请先选择 EEG 数据')
      this.loading = true
      try {
        const resp = await this.$http.post(`/music/recommend/by-dataset/${this.datasetId}`, { limit: this.limit, save_record: true })
        const data = this.$unwrap(resp) || {}
        this.plan = data.plan || null
        this.tracks = data.tracks || []
        this.$okMsg('音乐推荐已生成')
      } finally { this.loading = false }
    }
  }
}
</script>

<style scoped>
.tag-row { margin-top: 16px; display: flex; gap: 10px; flex-wrap: wrap; }
.track-col { margin-bottom: 16px; }
.music-card { min-height: 330px; }
.music-title { font-size: 18px; font-weight: 800; color: #1f2937; line-height: 1.4; }
.music-subtitle { margin-top: 8px; color: #718096; }
.score-line { margin-top: 12px; color: #409eff; }
.recommend-reason { min-height: 90px; color: #5f6b7a; line-height: 1.7; }
</style>
