import { useState, useEffect } from 'react';
import api from './api';
import './index.css';

function App() {
  const [stores, setStores] = useState([]);
  const [loading, setLoading] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [newStoreName, setNewStoreName] = useState('');
  const [activityLog, setActivityLog] = useState([]);
  const [showActivity, setShowActivity] = useState(true);
  const [metrics, setMetrics] = useState(null);
  const [expandedStore, setExpandedStore] = useState(null);
  const [storeHistory, setStoreHistory] = useState([]);

  useEffect(() => {
    fetchStores();
    fetchActivity();
    fetchMetrics();
    const interval = setInterval(() => {
      fetchStores();
      fetchActivity();
      fetchMetrics();
    }, 5000);
    return () => clearInterval(interval);
  }, []);

  const fetchStores = async () => {
    try {
      const response = await api.get('/stores');
      setStores(response.data);
    } catch (error) {
      console.error("Failed to fetch stores", error);
    }
  };

  const fetchActivity = async () => {
    try {
      const response = await api.get('/activity?limit=20');
      setActivityLog(response.data);
    } catch (error) {
      console.error("Failed to fetch activity", error);
    }
  };

  const fetchMetrics = async () => {
    try {
      const response = await api.get('/metrics');
      setMetrics(response.data);
    } catch (error) {
      console.error("Failed to fetch metrics", error);
    }
  };

  const handleCreateStore = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      await api.post('/stores', { name: newStoreName, type: 'medusa' });
      setNewStoreName('');
      setModalOpen(false);
      fetchStores();
      fetchActivity();
    } catch (error) {
      const msg = error.response?.data?.detail || error.response?.data?.error || "Failed to create store";
      alert(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteStore = async (id) => {
    if (!confirm("Are you sure you want to delete this store?")) return;
    try {
      await api.delete(`/stores/${id}`);
      fetchStores();
      fetchActivity();
    } catch (error) {
      const msg = error.response?.data?.detail || "Failed to delete store";
      alert(msg);
    }
  };

  const handleToggleHistory = async (storeId) => {
    if (expandedStore === storeId) {
      setExpandedStore(null);
      setStoreHistory([]);
      return;
    }
    setExpandedStore(storeId);
    try {
      const response = await api.get(`/stores/${storeId}/history`);
      setStoreHistory(response.data);
    } catch (error) {
      console.error("Failed to fetch history", error);
      setStoreHistory([]);
    }
  };

  const handleRollback = async (storeId, revision) => {
    if (!confirm(`Rollback to revision ${revision}?`)) return;
    try {
      await api.post(`/stores/${storeId}/rollback?revision=${revision}`);
      fetchActivity();
      handleToggleHistory(storeId);
    } catch (error) {
      const msg = error.response?.data?.detail || "Rollback failed";
      alert(msg);
    }
  };

  const formatTime = (timestamp) => {
    const date = new Date(timestamp);
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  };

  const actionColor = (action) => {
    switch (action) {
      case 'create': return 'text-blue-600 bg-blue-50';
      case 'delete': return 'text-orange-600 bg-orange-50';
      case 'status_change': return 'text-green-600 bg-green-50';
      case 'error': return 'text-red-600 bg-red-50';
      case 'rollback': return 'text-purple-600 bg-purple-50';
      default: return 'text-gray-600 bg-gray-50';
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 p-8">
      <div className="max-w-6xl mx-auto">
        <div className="flex justify-between items-center mb-8">
          <h1 className="text-3xl font-bold text-gray-900">Urumi Store Orchestrator</h1>
          <button
            onClick={() => setModalOpen(true)}
            className="bg-blue-600 text-white px-4 py-2 rounded-lg hover:bg-blue-700 transition"
          >
            + Create New Store
          </button>
        </div>

        {metrics && (
          <div className="flex gap-4 mb-6 flex-wrap">
            <div className="bg-white rounded-lg shadow-sm border border-gray-100 p-4 flex-1 min-w-[120px]">
              <p className="text-xs text-gray-500 uppercase tracking-wide">Stores</p>
              <p className="text-2xl font-bold text-gray-900">
                {metrics.total_stores}<span className="text-sm font-normal text-gray-400">/{metrics.max_stores}</span>
              </p>
            </div>
            <div className="bg-white rounded-lg shadow-sm border border-gray-100 p-4 flex-1 min-w-[120px]">
              <p className="text-xs text-gray-500 uppercase tracking-wide">Ready</p>
              <p className="text-2xl font-bold text-green-600">{metrics.ready}</p>
            </div>
            <div className="bg-white rounded-lg shadow-sm border border-gray-100 p-4 flex-1 min-w-[120px]">
              <p className="text-xs text-gray-500 uppercase tracking-wide">Provisioning</p>
              <p className="text-2xl font-bold text-yellow-600">{metrics.provisioning}</p>
            </div>
            <div className="bg-white rounded-lg shadow-sm border border-gray-100 p-4 flex-1 min-w-[120px]">
              <p className="text-xs text-gray-500 uppercase tracking-wide">Failed</p>
              <p className="text-2xl font-bold text-red-600">{metrics.failed}</p>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {stores.map((store) => (
            <div key={store.id} className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
              <div className="flex justify-between items-start mb-4">
                <div>
                  <h3 className="text-xl font-semibold text-gray-800">{store.name}</h3>
                  <p className="text-sm text-gray-500 capitalize">{store.type}</p>
                </div>
                <span className={`px-3 py-1 rounded-full text-xs font-medium ${
                  store.status === 'Ready' ? 'bg-green-100 text-green-800' :
                  store.status === 'Provisioning' ? 'bg-yellow-100 text-yellow-800' :
                  store.status === 'Failed' ? 'bg-red-100 text-red-800' :
                  'bg-gray-100 text-gray-800'
                }`}>
                  {store.status}
                </span>
              </div>

              {store.status === 'Failed' && store.error_message && (
                <div className="mb-4 p-2 bg-red-50 border border-red-200 rounded text-xs text-red-700">
                  {store.error_message}
                </div>
              )}

              <div className="mb-6">
                <p className="text-sm text-gray-600 mb-2">Store URL</p>
                {store.url ? (
                  <a href={store.url} target="_blank" rel="noopener noreferrer" className="text-blue-600 hover:underline break-all">
                    {store.url}
                  </a>
                ) : (
                  <span className="text-gray-400 italic">Pending...</span>
                )}
              </div>

              <div className="text-xs text-gray-400 mb-4">
                Created: {new Date(store.created_at).toLocaleString()}
              </div>

              <div className="flex justify-between pt-4 border-t border-gray-50">
                <button
                  onClick={() => handleToggleHistory(store.id)}
                  className="text-gray-500 hover:text-gray-700 text-sm font-medium"
                >
                  {expandedStore === store.id ? 'Hide History' : 'History'}
                </button>
                <button
                  onClick={() => handleDeleteStore(store.id)}
                  className="text-red-500 hover:text-red-700 text-sm font-medium"
                >
                  Delete Store
                </button>
              </div>

              {expandedStore === store.id && (
                <div className="mt-4 pt-4 border-t border-gray-100">
                  <p className="text-xs font-medium text-gray-500 uppercase mb-2">Helm Revisions</p>
                  {storeHistory.length === 0 ? (
                    <p className="text-xs text-gray-400">No history available.</p>
                  ) : (
                    <div className="space-y-2 max-h-40 overflow-y-auto">
                      {storeHistory.map((rev) => (
                        <div key={rev.revision} className="flex items-center justify-between text-xs bg-gray-50 rounded p-2">
                          <div>
                            <span className="font-medium text-gray-700">Rev {rev.revision}</span>
                            <span className={`ml-2 px-1.5 py-0.5 rounded ${
                              rev.status === 'deployed' ? 'bg-green-100 text-green-700' :
                              rev.status === 'superseded' ? 'bg-gray-200 text-gray-600' :
                              'bg-yellow-100 text-yellow-700'
                            }`}>{rev.status}</span>
                            <span className="ml-2 text-gray-400">{rev.description}</span>
                          </div>
                          {rev.status !== 'deployed' && (
                            <button
                              onClick={() => handleRollback(store.id, rev.revision)}
                              className="text-purple-600 hover:text-purple-800 font-medium ml-2"
                            >
                              Rollback
                            </button>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}

          {stores.length === 0 && (
            <div className="col-span-full text-center py-12 text-gray-500">
              No stores provisioned yet. Click "Create New Store" to get started.
            </div>
          )}
        </div>

        {/* Activity Log */}
        <div className="mt-8">
          <button
            onClick={() => setShowActivity(!showActivity)}
            className="flex items-center gap-2 text-lg font-semibold text-gray-700 mb-4 hover:text-gray-900"
          >
            <span className={`transform transition-transform ${showActivity ? 'rotate-90' : ''}`}>&#9654;</span>
            Activity Log
            <span className="text-sm font-normal text-gray-400">({activityLog.length} events)</span>
          </button>

          {showActivity && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
              {activityLog.length === 0 ? (
                <div className="p-6 text-center text-gray-400">No activity yet.</div>
              ) : (
                <div className="divide-y divide-gray-50 max-h-80 overflow-y-auto">
                  {activityLog.map((entry) => (
                    <div key={entry.id} className="px-4 py-3 flex items-start gap-3">
                      <span className={`px-2 py-0.5 rounded text-xs font-medium whitespace-nowrap mt-0.5 ${actionColor(entry.action)}`}>
                        {entry.action}
                      </span>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm text-gray-700">{entry.detail}</p>
                        {entry.store_name && (
                          <p className="text-xs text-gray-400 mt-0.5">{entry.store_name}</p>
                        )}
                      </div>
                      <span className="text-xs text-gray-400 whitespace-nowrap mt-0.5">
                        {formatTime(entry.timestamp)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {modalOpen && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-md w-full p-6">
            <h2 className="text-2xl font-bold mb-4">Create New Store</h2>
            <form onSubmit={handleCreateStore}>
              <div className="mb-4">
                <label className="block text-sm font-medium text-gray-700 mb-1">Store Name</label>
                <input
                  type="text"
                  required
                  value={newStoreName}
                  onChange={(e) => setNewStoreName(e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 outline-none"
                  placeholder="e.g., my-awesome-shop"
                />
              </div>
              <div className="mb-6">
                <label className="block text-sm font-medium text-gray-700 mb-1">Type</label>
                <select className="w-full px-3 py-2 border border-gray-300 rounded-lg bg-gray-50" disabled>
                  <option>MedusaJS</option>
                </select>
                <p className="text-xs text-gray-500 mt-1">WooCommerce coming soon</p>
              </div>
              <div className="flex justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="px-4 py-2 text-gray-600 hover:bg-gray-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
                >
                  {loading ? 'Creating...' : 'Create Store'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
