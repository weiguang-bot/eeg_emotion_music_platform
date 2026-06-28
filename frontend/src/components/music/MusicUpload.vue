<template>
  <div>
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>音乐干预</el-breadcrumb-item>
      <el-breadcrumb-item>歌曲上传与分析</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header">上传歌曲并进行音频调节特征分析</div>
      <el-form :model="form" label-width="100px">
        <el-row :gutter="18">
          <el-col :span="8"><el-form-item label="歌曲名"><el-input v-model="form.title" placeholder="不填则使用文件名"></el-input></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="歌手"><el-input v-model="form.artist" placeholder="例如：陈百强"></el-input></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="人工分类">
            <el-select v-model="form.user_category" clearable placeholder="不了解可不选，系统自动分析" style="width:100%">
              <el-option v-for="c in categories" :key="c.name" :label="c.name" :value="c.name"></el-option>
            </el-select>
          </el-form-item></el-col>
        </el-row>
        <el-form-item label="歌曲说明"><el-input v-model="form.description" placeholder="选填，说明歌曲来源或使用场景"></el-input></el-form-item>

        <el-upload
          drag
          action=""
          :auto-upload="false"
          :limit="1"
          :file-list="fileList"
          :on-change="handleFileChange"
          :on-remove="handleFileRemove">
          <i class="el-icon-upload"></i>
          <div class="el-upload__text">将歌曲文件拖到此处，或 <em>点击上传</em></div>
          <div class="el-upload__tip" slot="tip">支持 mp3/wav/flac/m4a/ogg/aac；安装 librosa 后可对更多格式做真实音频特征分析。</div>
        </el-upload>
        <div class="page-toolbar upload-actions">
          <el-button type="primary" icon="el-icon-upload2" :loading="uploading" @click="submitUpload">上传并分析歌曲</el-button>
          <el-button icon="el-icon-refresh" @click="loadLatestTrack">刷新最近上传结果</el-button>
          <el-button icon="el-icon-refresh-right" @click="loadCategories">刷新分类</el-button>
        </div>
      </el-form>
    </el-card>

    <el-card class="page-card" v-if="latestTrack">
      <div slot="header" class="card-header">
        <span>最近上传歌曲分析结果</span>
        <el-tag type="success" v-if="latestTrack.analysis_quality">{{ qualityText(latestTrack.analysis_quality) }}</el-tag>
      </div>
      <div class="track-title">{{ latestTrack.title }}</div>
      <div class="track-subtitle">{{ latestTrack.artist || '未知艺术家' }} ｜ 文件：{{ latestTrack.original_filename }}</div>
      <div class="tag-row">
        <el-tag type="primary">最终分类：{{ latestTrack.final_category || '-' }}</el-tag>
        <el-tag type="success">自动分类：{{ latestTrack.auto_category || '-' }}</el-tag>
        <el-tag type="info">分析后端：{{ latestTrack.analysis_backend || '-' }}</el-tag>
        <el-tag v-if="latestTrack.score_valid === false" type="danger">分数无效/默认值</el-tag>
      </div>
      <el-alert v-if="latestTrack.analysis_warning" type="warning" show-icon :closable="false" :title="latestTrack.analysis_warning" class="mt16"></el-alert>

      <el-divider content-position="left">基础音频特征</el-divider>
      <div class="metric-grid">
        <div class="metric-box"><div class="metric-label">时长</div><div class="metric-value">{{ audio.duration }} s</div></div>
        <div class="metric-box"><div class="metric-label">BPM</div><div class="metric-value">{{ audio.tempo }}</div></div>
        <div class="metric-box"><div class="metric-label">能量</div><div class="metric-value">{{ audio.energy }}</div></div>
        <div class="metric-box"><div class="metric-label">响度</div><div class="metric-value">{{ audio.loudness }}</div></div>
        <div class="metric-box"><div class="metric-label">RMS</div><div class="metric-value">{{ audio.rms }}</div></div>
        <div class="metric-box"><div class="metric-label">过零率</div><div class="metric-value">{{ audio.zero_crossing_rate }}</div></div>
        <div class="metric-box"><div class="metric-label">频谱重心</div><div class="metric-value">{{ audio.spectral_centroid }}</div></div>
        <div class="metric-box"><div class="metric-label">频谱带宽</div><div class="metric-value">{{ audio.spectral_bandwidth }}</div></div>
      </div>

      <el-divider content-position="left">情绪调节分数</el-divider>
      <div class="score-list">
        <div class="score-item" v-for="item in scoreItems" :key="item.key">
          <div class="score-head"><span>{{ item.name }}</span><strong>{{ item.value }}</strong></div>
          <el-progress :percentage="toPercent(item.value)" :stroke-width="12"></el-progress>
        </div>
      </div>

      <el-divider content-position="left">播放预览</el-divider>
      <audio class="audio-player" :src="fileUrl(latestTrack)" controls></audio>
    </el-card>

    <el-card class="page-card" v-else>
      <el-empty description="暂无最近上传歌曲，请先上传歌曲"></el-empty>
    </el-card>
  </div>
</template>

<script>
export default {
  name: 'MusicUpload',
  data () {
    return {
      form: { title: '', artist: '', user_category: '', description: '' },
      categories: [], fileList: [], selectedFile: null, uploading: false, latestTrack: null
    }
  },
  computed: {
    audio () { return (this.latestTrack && this.latestTrack.audio_features) || {} },
    scoreItems () {
      const t = this.latestTrack || {}
      return [
        { key: 'relax', name: '放松分数', value: t.relax_score },
        { key: 'soothe', name: '安抚分数', value: t.soothe_score },
        { key: 'positive', name: '积极唤醒', value: t.positive_score },
        { key: 'focus', name: '专注稳定', value: t.focus_score },
        { key: 'sleep', name: '睡眠助眠', value: t.sleep_score },
        { key: 'stress', name: '压力缓解', value: t.stress_relief_score },
        { key: 'quality', name: '质量分数', value: t.quality_score }
      ]
    }
  },
  created () { this.loadCategories(); this.loadLatestTrack() },
  methods: {
    normalizeTrack (data) {
      if (Array.isArray(data)) return data[0] || null
      if (data && data.track) return data.track
      return data || null
    },
    qualityText (q) {
      const map = { real_audio_features: '已完成真实音频分析', fallback_default: '默认特征', limited: '有限分析' }
      return map[q] || q
    },
    toPercent (v) {
      const n = Number(v || 0)
      return Math.max(0, Math.min(100, Math.round(n * 100)))
    },
    fileUrl (track) {
      if (!track) return ''
      const rawUrl = track.play_url || `/api/music/library/file/${track.id}`
      const token = localStorage.getItem('token') || sessionStorage.getItem('token') || ''
      const joiner = rawUrl.indexOf('?') >= 0 ? '&' : '?'
      return token ? `${rawUrl}${joiner}token=${encodeURIComponent(token)}` : rawUrl
    },
    handleFileChange (file, fileList) { this.fileList = fileList.slice(-1); this.selectedFile = file.raw },
    handleFileRemove () { this.fileList = []; this.selectedFile = null },
    async loadCategories () {
      const resp = await this.$http.get('/music/library/categories')
      const data = this.$unwrap(resp)
      this.categories = Array.isArray(data) ? data : []
    },
    async loadLatestTrack () {
      try {
        const resp = await this.$http.get('/music/library/tracks/latest')
        this.latestTrack = this.normalizeTrack(this.$unwrap(resp))
      } catch (e) { this.latestTrack = null }
    },
    async submitUpload () {
      if (!this.selectedFile) return this.$msg.warning('请先选择歌曲文件')
      const fd = new FormData()
      fd.append('file', this.selectedFile)
      Object.keys(this.form).forEach(k => fd.append(k, this.form[k] || ''))
      this.uploading = true
      try {
        const resp = await this.$http.post('/music/library/upload', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
        this.latestTrack = this.normalizeTrack(this.$unwrap(resp))
        this.$okMsg('歌曲上传并分析完成')
        this.fileList = []
        this.selectedFile = null
      } finally { this.uploading = false }
    }
  }
}
</script>

<style scoped>
.upload-actions { margin-top: 18px; }
.card-header { display: flex; justify-content: space-between; align-items: center; }
.track-title { font-size: 24px; font-weight: 800; color: #1f2937; }
.track-subtitle { margin-top: 8px; color: #718096; }
.tag-row { margin-top: 14px; display: flex; flex-wrap: wrap; gap: 10px; }
.mt16 { margin-top: 16px; }
.score-list { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 16px; }
.score-item { padding: 14px; border: 1px solid #e5e7eb; border-radius: 10px; background: #fff; }
.score-head { display: flex; justify-content: space-between; margin-bottom: 10px; }
</style>
