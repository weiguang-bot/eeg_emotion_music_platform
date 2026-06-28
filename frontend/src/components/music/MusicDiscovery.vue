<template>
  <div>
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>音乐干预</el-breadcrumb-item>
      <el-breadcrumb-item>音乐广场</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header">分类歌曲、搜索、热门与歌单</div>
      <div class="page-toolbar">
        <el-input v-model="keyword" placeholder="输入歌曲名、歌手或关键词" clearable style="width: 280px" @keyup.enter.native="searchTracks"></el-input>
        <el-select v-model="category" clearable placeholder="选择分类" style="width: 220px">
          <el-option v-for="c in categories" :key="c.name" :label="c.name" :value="c.name"></el-option>
        </el-select>
        <el-button type="primary" icon="el-icon-search" @click="searchTracks">搜索歌曲</el-button>
        <el-button icon="el-icon-time" @click="loadRecent">最近上传</el-button>
        <el-button icon="el-icon-star-off" @click="loadPopular">热门歌曲</el-button>
        <el-button v-if="canCreatePlaylist" icon="el-icon-folder-add" @click="createDefaultPlaylists">生成默认歌单</el-button>
      </div>

      <el-tabs v-model="activeTab">
        <el-tab-pane label="歌曲列表" name="tracks">
          <el-empty v-if="tracks.length === 0" description="暂无歌曲"></el-empty>
          <el-row :gutter="16" v-else>
            <el-col :span="8" v-for="track in tracks" :key="track.id" class="track-col">
              <el-card shadow="hover" class="track-card">
                <div class="track-title">{{ track.title }}</div>
                <div class="track-subtitle">{{ track.artist || '未知艺术家' }} · {{ track.final_category || '-' }} · {{ track.tempo || 0 }} BPM</div>
                <p class="desc">{{ track.category_description || '基于音频特征计算调节分数，用于情绪干预推荐。' }}</p>
                <div class="score-tags">
                  <el-tag size="mini">放松 {{ track.relax_score }}</el-tag>
                  <el-tag size="mini" type="success">安抚 {{ track.soothe_score }}</el-tag>
                  <el-tag size="mini" type="warning">积极 {{ track.positive_score }}</el-tag>
                </div>
                <audio class="audio-player player" :src="fileUrl(track)" controls></audio>
              </el-card>
            </el-col>
          </el-row>
        </el-tab-pane>

        <el-tab-pane label="分类入口" name="categories">
          <el-row :gutter="16">
            <el-col :span="8" v-for="c in categories" :key="c.name" class="cat-col">
              <el-card shadow="hover" class="cat-card" @click.native="loadByCategory(c.name)">
                <div class="cat-name">{{ c.name }}</div>
                <div class="cat-desc">{{ c.description }}</div>
                <el-button size="mini" type="primary" plain>查看该分类歌曲</el-button>
              </el-card>
            </el-col>
          </el-row>
        </el-tab-pane>

        <el-tab-pane label="歌单" name="playlists">
          <el-row :gutter="16">
            <el-col :span="8" v-for="p in playlists" :key="p.id" class="cat-col">
              <el-card shadow="hover" class="cat-card" @click.native="loadPlaylist(p)">
                <div class="cat-name">{{ p.name }}</div>
                <div class="cat-desc">{{ p.description || '系统默认歌单' }}</div>
                <el-tag size="mini">{{ p.playlist_type }}</el-tag>
              </el-card>
            </el-col>
          </el-row>
        </el-tab-pane>
      </el-tabs>
    </el-card>
  </div>
</template>

<script>
export default {
  name: 'MusicDiscovery',
  data () {
    return { activeTab: 'tracks', keyword: '', category: '', categories: [], tracks: [], playlists: [] }
  },
  computed: {
    canCreatePlaylist () {
      const text = localStorage.getItem('user') || sessionStorage.getItem('user') || '{}'
      let user = {}
      try { user = JSON.parse(text) } catch (e) { user = {} }
      return ['researcher', 'admin'].includes(user.role)
    }
  },
  created () {
    this.loadCategories()
    this.loadPlaylists()
    this.loadRecent()
  },
  methods: {
    fileUrl (track) {
      const rawUrl = track.play_url || `/api/music/library/file/${track.id}`
      const token = localStorage.getItem('token') || sessionStorage.getItem('token') || ''
      const joiner = rawUrl.indexOf('?') >= 0 ? '&' : '?'
      return token ? `${rawUrl}${joiner}token=${encodeURIComponent(token)}` : rawUrl
    },
    async loadCategories () {
      const resp = await this.$http.get('/music/discovery/categories')
      const data = this.$unwrap(resp)
      this.categories = Array.isArray(data) ? data : []
    },
    async loadPlaylists () {
      const resp = await this.$http.get('/music/discovery/playlists')
      const data = this.$unwrap(resp)
      this.playlists = Array.isArray(data) ? data : []
    },
    async searchTracks () {
      const resp = await this.$http.get('/music/discovery/search', { params: { keyword: this.keyword, category: this.category, limit: 50 } })
      const data = this.$unwrap(resp)
      this.tracks = Array.isArray(data) ? data : []
      this.activeTab = 'tracks'
    },
    async loadRecent () {
      const resp = await this.$http.get('/music/discovery/recent', { params: { limit: 30 } })
      const data = this.$unwrap(resp)
      this.tracks = Array.isArray(data) ? data : []
      this.activeTab = 'tracks'
    },
    async loadPopular () {
      const resp = await this.$http.get('/music/discovery/popular', { params: { limit: 30 } })
      const data = this.$unwrap(resp)
      this.tracks = Array.isArray(data) ? data : []
      this.activeTab = 'tracks'
    },
    async loadByCategory (category) {
      this.category = category
      const resp = await this.$http.get(`/music/discovery/category/${encodeURIComponent(category)}`, { params: { limit: 50 } })
      const data = this.$unwrap(resp)
      this.tracks = Array.isArray(data) ? data : []
      this.activeTab = 'tracks'
    },
    async createDefaultPlaylists () {
      await this.$http.post('/music/discovery/playlists/default')
      this.$okMsg('默认歌单已生成或补齐')
      this.loadPlaylists()
    },
    async loadPlaylist (playlist) {
      const resp = await this.$http.get(`/music/discovery/playlists/${playlist.id}`)
      const data = this.$unwrap(resp) || {}
      this.tracks = data.tracks || []
      this.activeTab = 'tracks'
    }
  }
}
</script>

<style scoped>
.track-col, .cat-col { margin-bottom: 16px; }
.track-card { min-height: 300px; }
.track-title { font-size: 18px; font-weight: 800; color: #1f2937; }
.track-subtitle { margin-top: 8px; color: #718096; line-height: 1.5; }
.desc { color: #64748b; line-height: 1.7; min-height: 52px; }
.player { margin-top: 14px; }
.cat-card { min-height: 150px; cursor: pointer; transition: all .2s; }
.cat-card:hover { transform: translateY(-2px); }
.cat-name { font-size: 18px; font-weight: 800; color: #1f2937; }
.cat-desc { margin: 10px 0 14px; color: #64748b; line-height: 1.7; min-height: 46px; }
</style>
