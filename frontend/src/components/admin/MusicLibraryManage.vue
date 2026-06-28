<template>
  <div>
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>系统管理</el-breadcrumb-item>
      <el-breadcrumb-item>音乐库管理</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header">音乐库筛选</div>
      <el-form :inline="true" label-width="80px">
        <el-form-item label="关键词">
          <el-input
            v-model="keyword"
            clearable
            prefix-icon="el-icon-search"
            placeholder="搜索歌曲名或艺术家"
            style="width: 260px"
            @keyup.enter.native="loadTracks"
          ></el-input>
        </el-form-item>
        <el-form-item label="音乐分类">
          <el-select v-model="category" clearable placeholder="全部分类" style="width: 180px" @change="loadTracks">
            <el-option v-for="item in categories" :key="item.name" :label="item.name" :value="item.name"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" icon="el-icon-search" :loading="loading" @click="loadTracks">查询</el-button>
          <el-button @click="resetFilter">重置</el-button>
          <el-button icon="el-icon-refresh" @click="loadCategories">刷新分类</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="page-card">
      <div slot="header" class="card-header-row">
        <span>音乐库列表</span>
        <el-tag type="info">管理员查看全部歌曲元信息</el-tag>
      </div>

      <el-table :data="tracks" border stripe v-loading="loading">
        <el-table-column type="index" label="序号" width="70"></el-table-column>
        <el-table-column prop="title" label="歌曲名称" min-width="180" show-overflow-tooltip></el-table-column>
        <el-table-column prop="artist" label="艺术家" width="140" show-overflow-tooltip></el-table-column>
        <el-table-column prop="final_category" label="最终分类" width="140" show-overflow-tooltip></el-table-column>
        <el-table-column prop="auto_category" label="自动分类" width="140" show-overflow-tooltip></el-table-column>
        <el-table-column label="可见性" width="100">
          <template slot-scope="scope">
            <el-tag size="mini" :type="scope.row.visibility === 'public' ? 'success' : 'info'">
              {{ scope.row.visibility || 'public' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="user_id" label="上传用户ID" width="110"></el-table-column>
        <el-table-column prop="tempo" label="BPM" width="90"></el-table-column>
        <el-table-column prop="energy" label="能量" width="90"></el-table-column>
        <el-table-column prop="status" label="状态" width="100"></el-table-column>
        <el-table-column label="操作" width="250" fixed="right">
          <template slot-scope="scope">
            <el-button size="mini" icon="el-icon-edit" @click="openEdit(scope.row)">编辑</el-button>
            <el-button size="mini" type="warning" icon="el-icon-refresh" @click="analyzeTrack(scope.row)">重分析</el-button>
            <el-button size="mini" type="danger" icon="el-icon-delete" @click="removeTrack(scope.row)">下架</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-if="!loading && tracks.length === 0" description="暂无音乐数据"></el-empty>
    </el-card>

    <el-dialog title="编辑歌曲信息" :visible.sync="dialogVisible" width="560px" :close-on-click-modal="false">
      <el-form :model="form" label-width="100px">
        <el-form-item label="歌曲名称">
          <el-input v-model="form.title"></el-input>
        </el-form-item>
        <el-form-item label="艺术家">
          <el-input v-model="form.artist"></el-input>
        </el-form-item>
        <el-form-item label="专辑">
          <el-input v-model="form.album"></el-input>
        </el-form-item>
        <el-form-item label="最终分类">
          <el-select v-model="form.final_category" clearable style="width: 100%">
            <el-option v-for="item in categories" :key="item.name" :label="item.name" :value="item.name"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item label="可见性">
          <el-select v-model="form.visibility" style="width: 100%">
            <el-option label="公共音乐" value="public"></el-option>
            <el-option label="私有音乐" value="private"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="form.status" style="width: 100%">
            <el-option label="active" value="active"></el-option>
            <el-option label="inactive" value="inactive"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="4"></el-input>
        </el-form-item>
      </el-form>
      <div slot="footer">
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveTrack">保存</el-button>
      </div>
    </el-dialog>
  </div>
</template>

<script>
export default {
  name: 'MusicLibraryManage',

  data () {
    return {
      tracks: [],
      categories: [],
      keyword: '',
      category: '',
      loading: false,
      saving: false,
      dialogVisible: false,
      form: {}
    }
  },

  created () {
    this.loadCategories()
    this.loadTracks()
  },

  methods: {
    async loadCategories () {
      try {
        const resp = await this.$http.get('/music/library/categories')
        const data = this.$unwrap(resp)
        this.categories = Array.isArray(data) ? data : []
      } catch (e) {
        this.categories = []
      }
    },

    async loadTracks () {
      this.loading = true
      try {
        const resp = await this.$http.get('/music/library/tracks', {
          params: {
            keyword: this.keyword,
            category: this.category,
            limit: 300
          }
        })
        const data = this.$unwrap(resp)
        this.tracks = Array.isArray(data) ? data : []
      } finally {
        this.loading = false
      }
    },

    resetFilter () {
      this.keyword = ''
      this.category = ''
      this.loadTracks()
    },

    openEdit (row) {
      this.form = Object.assign({}, row)
      this.dialogVisible = true
    },

    async saveTrack () {
      if (!this.form.id) return
      this.saving = true
      try {
        await this.$http.put(`/music/library/tracks/${this.form.id}`, this.form)
        this.$msg.success('歌曲信息已保存')
        this.dialogVisible = false
        await this.loadTracks()
      } finally {
        this.saving = false
      }
    },

    async analyzeTrack (row) {
      try {
        await this.$confirm(`确定重新分析「${row.title || row.original_filename}」吗？`, '提示', {
          type: 'warning'
        })
        await this.$http.post(`/music/library/tracks/${row.id}/analyze`, {
          user_category: row.final_category || row.user_category
        })
        this.$msg.success('重新分析完成')
        await this.loadTracks()
      } catch (e) {
        if (e !== 'cancel' && e !== 'close') {
          this.$msg.error('重新分析失败')
        }
      }
    },

    async removeTrack (row) {
      try {
        await this.$confirm(`确定下架「${row.title || row.original_filename}」吗？`, '提示', {
          type: 'warning'
        })
        await this.$http.delete(`/music/library/tracks/${row.id}`)
        this.$msg.success('歌曲已下架')
        await this.loadTracks()
      } catch (e) {
        if (e !== 'cancel' && e !== 'close') {
          this.$msg.error('下架失败')
        }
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
